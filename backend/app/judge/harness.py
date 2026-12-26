"""Compile or run one submission and measure it.

This file uses only the Python standard library on purpose. Both runners start it as its
own small process, so both modes measure time and memory in exactly the same way:

1. LocalRunner runs it directly on this machine (tests and local dev).
2. DockerRunner runs a copy of it inside a locked-down container (production).

Why a separate process: Linux's peak-memory figure (ru_maxrss) carries over the memory of
whichever process started the program. Started from the API or worker (around 90 MB), every
submission would look huge. Started from this small script, the floor is about 10 MB.

All files live in one working folder (the "box"): the source file, input.txt,
output.txt and error.txt.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import resource
import signal
import subprocess
import threading
import time
from pathlib import Path

LANGUAGES = {
    "cpp": {
        "source": "main.cpp",
        "compile": ["g++", "-O2", "-std=c++17", "-o", "main", "main.cpp"],
        "run": ["./main"],
    },
    "c": {
        "source": "main.c",
        "compile": ["gcc", "-O2", "-std=c17", "-o", "main", "main.c", "-lm"],
        "run": ["./main"],
    },
    "python": {
        "source": "main.py",
        "compile": ["python3", "-m", "py_compile", "main.py"],
        "run": ["python3", "main.py"],
    },
}

OUTPUT_LIMIT_BYTES = 16 << 20  # 16 MB: room for big answers, still stops endless printing
STACK_BYTES = 8 << 20  # 8 MB, the usual Linux default
COMPILE_TIMEOUT_S = 20


def compile_source(box: Path, language: str) -> dict:
    """Compile (C++) or syntax-check (Python). Returns {"ok": bool, "output": str}."""
    spec = LANGUAGES[language]
    try:
        proc = subprocess.run(
            spec["compile"],
            cwd=box,
            capture_output=True,
            text=True,
            timeout=COMPILE_TIMEOUT_S,
        )
    except subprocess.TimeoutExpired:
        return {"ok": False, "output": "Compilation took too long."}
    return {"ok": proc.returncode == 0, "output": (proc.stdout + proc.stderr)[-4000:]}


def run_program(box: Path, language: str, time_limit_ms: int, memory_limit_mb: int) -> dict:
    """Run the compiled program once with box/input.txt as stdin.

    Limits applied to the child process:
      - CPU time (RLIMIT_CPU): the kernel sends SIGXCPU when it is used up.
      - Address space (RLIMIT_AS): allocations beyond the memory limit fail.
      - File size (RLIMIT_FSIZE): stops programs that print endlessly.
      - Wall clock: a timer kills the whole process group, which catches programs
        that sleep or block forever without using CPU.
    """
    spec = LANGUAGES[language]
    cpu_s = max(1, math.ceil(time_limit_ms / 1000))
    wall_s = time_limit_ms / 1000 * 2 + 1
    memory_bytes = memory_limit_mb * 1024 * 1024

    def set_limits() -> None:  # runs in the child, just before the program starts
        resource.setrlimit(resource.RLIMIT_CPU, (cpu_s, cpu_s + 1))
        resource.setrlimit(resource.RLIMIT_AS, (memory_bytes, memory_bytes))
        resource.setrlimit(resource.RLIMIT_FSIZE, (OUTPUT_LIMIT_BYTES, OUTPUT_LIMIT_BYTES))
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
        # The same 8 MB stack on every machine, so very deep recursion fails the same way everywhere.
        hard = resource.getrlimit(resource.RLIMIT_STACK)[1]
        stack = STACK_BYTES if hard == resource.RLIM_INFINITY else min(STACK_BYTES, hard)
        resource.setrlimit(resource.RLIMIT_STACK, (stack, hard))

    timed_out = threading.Event()
    with (
        open(box / "input.txt", "rb") as fin,
        open(box / "output.txt", "wb") as fout,
        open(box / "error.txt", "wb") as ferr,
    ):
        start = time.monotonic()
        proc = subprocess.Popen(
            spec["run"],
            cwd=box,
            stdin=fin,
            stdout=fout,
            stderr=ferr,
            preexec_fn=set_limits,
            start_new_session=True,  # own process group, so we can kill it and any children
        )

        def kill_group() -> None:
            timed_out.set()
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass

        timer = threading.Timer(wall_s, kill_group)
        timer.start()
        try:
            # wait4 gives the resource usage of exactly this child: CPU time and peak memory.
            _, status, usage = os.wait4(proc.pid, 0)
        finally:
            timer.cancel()
        wall_ms = int((time.monotonic() - start) * 1000)

    exit_code = os.waitstatus_to_exitcode(status)  # negative number = killed by that signal
    proc.returncode = exit_code
    killed_by = -exit_code if exit_code < 0 else 0
    output_size = (box / "output.txt").stat().st_size
    stderr_tail = (box / "error.txt").read_bytes()[-2000:].decode(errors="replace")

    return {
        "exit_code": exit_code,
        "signal": killed_by,
        "cpu_ms": int((usage.ru_utime + usage.ru_stime) * 1000),
        "wall_ms": wall_ms,
        "memory_kb": usage.ru_maxrss,  # Linux reports kilobytes
        "timed_out": timed_out.is_set(),
        "output_exceeded": killed_by == signal.SIGXFSZ or output_size >= OUTPUT_LIMIT_BYTES,
        "stderr": stderr_tail,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="JudgeBox sandbox harness")
    sub = parser.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("compile")
    c.add_argument("--lang", required=True, choices=LANGUAGES)
    r = sub.add_parser("run")
    r.add_argument("--lang", required=True, choices=LANGUAGES)
    r.add_argument("--time-ms", type=int, required=True)
    r.add_argument("--memory-mb", type=int, required=True)
    args = parser.parse_args()

    box = Path.cwd()
    if args.cmd == "compile":
        result = compile_source(box, args.lang)
    else:
        result = run_program(box, args.lang, args.time_ms, args.memory_mb)
    print(json.dumps(result))  # the last line of stdout is read by DockerRunner


if __name__ == "__main__":
    main()
