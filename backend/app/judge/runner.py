"""Ways to execute untrusted code. All return the same dictionaries as harness.py.

LocalRunner and DockerRunner are here; the WebAssembly sandbox is in wasm.py."""

from __future__ import annotations

import json
import logging
import subprocess
import sys
from functools import lru_cache
from pathlib import Path
from typing import Protocol

from . import harness

log = logging.getLogger(__name__)


class Runner(Protocol):
    def compile(self, box: Path, language: str) -> dict: ...

    def run(self, box: Path, language: str, time_limit_ms: int, memory_limit_mb: int) -> dict: ...


HARNESS_PATH = Path(harness.__file__)


class LocalRunner:
    """Runs code on this machine through harness.py, with resource limits.

    Good for tests and local development. NOT a security boundary: the code can read
    files and use the network as your user. Use DockerRunner for anything public.
    """

    def _call_harness(self, box: Path, args: list[str], timeout_s: float) -> dict:
        try:
            proc = subprocess.run(
                [sys.executable, str(HARNESS_PATH), *args],
                cwd=box,
                capture_output=True,
                text=True,
                timeout=timeout_s,
            )
        except subprocess.TimeoutExpired:
            return {"internal_error": "harness did not finish in time"}
        lines = proc.stdout.strip().splitlines()
        if proc.returncode != 0 or not lines:
            return {"internal_error": proc.stderr[-500:] or "harness printed nothing"}
        return json.loads(lines[-1])

    def compile(self, box: Path, language: str) -> dict:
        result = self._call_harness(box, ["compile", "--lang", language], harness.COMPILE_TIMEOUT_S + 10)
        if "ok" not in result:
            log.error("local compile failed: %s", result)
            return {"ok": False, "output": "The judge could not compile this submission. Try again."}
        return result

    def run(self, box: Path, language: str, time_limit_ms: int, memory_limit_mb: int) -> dict:
        args = ["run", "--lang", language, "--time-ms", str(time_limit_ms), "--memory-mb", str(memory_limit_mb)]
        return self._call_harness(box, args, timeout_s=time_limit_ms / 1000 * 2 + 15)


class DockerRunner:
    """Runs every compile and every test in a fresh, locked-down container.

    The container has no network, a read-only filesystem (except the box and /tmp),
    no Linux capabilities, a non-root user, a process limit (stops fork bombs) and a
    cgroup memory limit. Inside it, harness.py applies the same CPU, memory and output
    limits as LocalRunner, so measurements are identical.

    The box folder must have the same path on the host and inside the worker container,
    because Docker resolves bind-mount paths on the host (see docker-compose.yml).
    """

    COMPILE_MEMORY_MB = 512
    SANDBOX_OVERHEAD_MB = 64  # room for the harness itself, on top of the program's limit

    def __init__(self, image: str):
        import docker  # imported here so tests and local mode don't need a Docker daemon

        self.client = docker.from_env()
        self.image = image

    def _run_container(self, box: Path, command: list[str], memory_mb: int, timeout_s: float) -> dict:
        container = self.client.containers.run(
            self.image,
            command,
            detach=True,
            network_mode="none",
            mem_limit=f"{memory_mb}m",
            memswap_limit=f"{memory_mb}m",
            nano_cpus=1_000_000_000,  # one CPU
            pids_limit=64,
            read_only=True,
            tmpfs={"/tmp": "rw,size=64m"},
            cap_drop=["ALL"],
            security_opt=["no-new-privileges"],
            user="65534:65534",  # "nobody"
            volumes={str(box): {"bind": "/box", "mode": "rw"}},
            working_dir="/box",
        )
        try:
            try:
                container.wait(timeout=timeout_s)
            except Exception:  # the Docker SDK raises a requests timeout here
                container.kill()
                return {"internal_error": "sandbox did not finish in time"}
            container.reload()
            if container.attrs["State"].get("OOMKilled"):
                return {"oom_killed": True}
            lines = container.logs(stdout=True, stderr=False).decode(errors="replace").strip().splitlines()
            if not lines:
                return {"internal_error": "sandbox printed nothing"}
            return json.loads(lines[-1])
        finally:
            container.remove(force=True)

    def compile(self, box: Path, language: str) -> dict:
        result = self._run_container(
            box,
            ["python3", "/judge/harness.py", "compile", "--lang", language],
            self.COMPILE_MEMORY_MB,
            timeout_s=harness.COMPILE_TIMEOUT_S + 30,
        )
        if "ok" not in result:
            log.error("compile failed in sandbox: %s", result)
            return {"ok": False, "output": "The judge could not compile this submission. Try again."}
        return result

    def run(self, box: Path, language: str, time_limit_ms: int, memory_limit_mb: int) -> dict:
        command = [
            "python3", "/judge/harness.py", "run",
            "--lang", language,
            "--time-ms", str(time_limit_ms),
            "--memory-mb", str(memory_limit_mb),
        ]
        return self._run_container(
            box,
            command,
            memory_limit_mb + self.SANDBOX_OVERHEAD_MB,
            timeout_s=time_limit_ms / 1000 * 2 + 30,  # wall limit plus container start-up
        )


@lru_cache(maxsize=1)
def get_runner(kind: str, image: str) -> Runner:
    if kind == "docker":
        return DockerRunner(image)
    if kind == "wasm":
        from .wasm import WasmRunner  # imported here so other modes don't need wasmtime

        return WasmRunner.from_settings()
    return LocalRunner()
