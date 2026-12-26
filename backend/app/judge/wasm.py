"""The WebAssembly sandbox (RUNNER=wasm).

Runs submissions inside Wasmtime, a WebAssembly runtime, instead of Docker. It needs no
special permissions, so JudgeBox can run on hosts that don't allow Docker, such as free
cloud plans. It is a real sandbox, not the "local" development runner.

How it keeps code contained:
- C and C++ are compiled to WebAssembly by Zig's copy of clang (target wasm32-wasi).
  Python runs on CPython built for WebAssembly.
- A WebAssembly program can only use what the host hands it. Here that is stdin (the test
  input), stdout and stderr, plus, for Python, a read-only standard library and the source
  file. No network, no other files, no other programs, no sleeping.
- Time is measured in fuel: Wasmtime counts the instructions a program executes and stops
  it when its budget runs out. The same program on the same input always uses the same
  fuel, so a slow or busy server never turns an Accepted into a Time Limit Exceeded. Fuel
  is converted to milliseconds with rates calibrated against native g++ and CPython.
- Memory is capped exactly: the program's memory cannot grow past the problem's limit.
- Output is capped while it is written.
- The compiler is the one part that runs as a normal program. It runs as the unprivileged
  "nobody" user (when the server runs as root, as in Docker images), with CPU, memory and
  file-size limits, and the source may only include standard headers.

Run `python -m app.judge.wasm prepare` once (the Dockerfile does) to build the C/C++
support files and precompile the Python interpreter, so the first submission is fast.
"""

from __future__ import annotations

import argparse
import ctypes
import hashlib
import logging
import os
import platform
import re
import resource
import shutil
import signal
import subprocess
import tempfile
import threading
import time
from collections import OrderedDict
from pathlib import Path

import wasmtime
import wasmtime._sharedmemory

from ..memory import release_memory
from .harness import LANGUAGES, OUTPUT_LIMIT_BYTES, STACK_BYTES

log = logging.getLogger(__name__)

FILES = Path(__file__).with_name("wasm_files")
NOBODY = 65534
PAGE = 65536  # bytes in a WebAssembly memory page
STDERR_TAIL_BYTES = 8000

# Fuel per millisecond of native CPU time, measured on the same machine as the native
# g++ and CPython timings the problems' limits were set with (see LEARN.md).
FUEL_PER_MS = {"cpp": 20_000_000, "c": 20_000_000, "python": 50_000_000}

COMPILE_CPU_S = 30  # CPU seconds the compiler may use
COMPILE_WALL_S = 120  # generous: small cloud plans have a fraction of a CPU
WALL_FACTOR = 60  # wall-clock safety net: this many times the time limit, at least 20 s
MIN_WALL_S = 20
EPOCH_TICK_S = 0.05

# -UNDEBUG keeps assert() working, as with g++ -O2 (Zig defines NDEBUG when optimizing).
TARGET = ["-target", "wasm32-wasi", "-O2", "-UNDEBUG", "-s", f"-Wl,-z,stack-size={STACK_BYTES}"]
CXX_FLAGS = [*TARGET, "-std=gnu++17"]
C_FLAGS = [*TARGET, "-std=gnu17"]

# x86-64 features every server CPU of the last 15 years has (no AVX, which varies by host).
BASELINE_X86_FEATURES = ("has_sse3", "has_ssse3", "has_sse41", "has_sse42", "has_popcnt")

# WASI error numbers
ENOSYS = 52

PYTHON_SYNTAX_CHECK = """
import sys
try:
    compile(open('/box/main.py', 'rb').read(), 'main.py', 'exec')
except SyntaxError as e:
    import traceback
    traceback.print_exception(e, limit=0)
    sys.exit(1)
"""
PYTHON_NOISE = ("Could not find platform independent libraries",)

TRAP_REASONS = {
    wasmtime.TrapCode.UNREACHABLE: "it aborted (abort, a failed assert, or an uncaught error)",
    wasmtime.TrapCode.STACK_OVERFLOW: "stack overflow (recursion too deep)",
    wasmtime.TrapCode.INTEGER_DIVISION_BY_ZERO: "integer division by zero",
    wasmtime.TrapCode.INTEGER_OVERFLOW: "integer overflow in a division",
    wasmtime.TrapCode.MEMORY_OUT_OF_BOUNDS: "it accessed memory outside its own",
    wasmtime.TrapCode.BAD_CONVERSION_TO_INTEGER: "a number too big to convert to an integer",
    wasmtime.TrapCode.INDIRECT_CALL_TO_NULL: "it called a null function pointer",
    wasmtime.TrapCode.TABLE_OUT_OF_BOUNDS: "it called through an invalid function pointer",
    wasmtime.TrapCode.BAD_SIGNATURE: "it called a function through the wrong type of pointer",
}


def _fix_shared_memory_extern() -> None:
    """wasmtime-py 51 passes a pointer to a pointer when linking a shared memory."""
    from wasmtime import _ffi as ffi

    def _as_extern(self):
        union = ffi.wasmtime_extern_union(sharedmemory=self.ptr())
        return ffi.wasmtime_extern_t(ffi.WASMTIME_EXTERN_SHAREDMEMORY, union)

    wasmtime._sharedmemory.SharedMemory._as_extern = _as_extern


_fix_shared_memory_extern()


# ---------- source checks ----------

INCLUDE_NAME = re.compile(r"[A-Za-z0-9_+./-]+")


def check_source(source: str) -> str | None:
    """Reject sources that try to read files through the preprocessor. Returns a message or None.

    The compiler runs as "nobody", which already keeps secrets out of reach; this is a
    second layer. Only <standard> headers may be included, and #embed and .incbin are out.
    """
    text = re.sub(r"\\\r?\n", "", source)  # join lines continued with a backslash
    text = text.replace("%:", "#").replace("??=", "#")  # digraph and trigraph spellings of #
    for match in re.finditer(r"^[ \t]*#[ \t]*(\w+)(.*)$", text, re.M):
        directive, rest = match.group(1), match.group(2).strip()
        if directive in ("include", "include_next", "import"):
            header = re.match(r"<([^<>]*)>", rest)
            name = header.group(1).strip() if header else ""
            if not header or not INCLUDE_NAME.fullmatch(name) or name.startswith("/") or ".." in name:
                return (
                    f"Only standard headers can be included, like #include <vector>.\n"
                    f"Not allowed here: #{directive} {rest}"
                )
        elif directive == "embed":
            return "#embed is not allowed."
    for word in ("__has_include", "__has_embed", "incbin"):
        if word in text:
            return f"{word} is not allowed."
    return None


# ---------- running the compiler ----------

def _limit_compiler(drop_privileges: bool = True) -> None:
    """Runs in the compiler's process just before it starts."""
    resource.setrlimit(resource.RLIMIT_CPU, (COMPILE_CPU_S, COMPILE_CPU_S + 1))
    # The linker briefly sizes its output file like the program's whole memory (sparse), so a
    # big global array needs room here. 4 GB is the most memory a WebAssembly program can have.
    resource.setrlimit(resource.RLIMIT_FSIZE, (4 << 30, 4 << 30))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    resource.setrlimit(resource.RLIMIT_AS, (4 << 30, 4 << 30))
    if drop_privileges and os.geteuid() == 0:  # drop to "nobody": no access to the server's files or secrets
        os.setgroups([])
        os.setgid(NOBODY)
        os.setuid(NOBODY)


def _make_sandbox_owned(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)
    if os.geteuid() == 0:
        os.chown(path, NOBODY, NOBODY)


def find_zig() -> str:
    try:
        import ziglang
    except ImportError:
        return shutil.which("zig") or "zig"
    return str(Path(ziglang.__file__).with_name("zig"))


def _engine_config() -> wasmtime.Config:
    config = wasmtime.Config()
    config.consume_fuel = True  # time limits
    config.epoch_interruption = True  # wall-clock safety net
    config.wasm_threads = True  # the Python build's memory is a "shared" memory
    config.shared_memory = True
    config.max_wasm_stack = STACK_BYTES  # same 8 MB stack as the other runners
    # Wasmtime refuses a stack bigger than its async stack size (2 MB by default), even
    # though we never run asynchronously; wasmtime-py only exposes this setting through ffi.
    from wasmtime import _ffi as ffi

    ffi.wasmtime_config_async_stack_size_set(config.ptr(), STACK_BYTES + (1 << 20))
    config.cranelift_opt_level = "speed"
    if platform.machine() in ("x86_64", "AMD64"):
        # Machine code for a common baseline CPU, not "whatever this machine has". The Python
        # interpreter is compiled once on the build machine; cloud hosts often run on a
        # different CPU, and code using features that CPU lacks would be thrown away and
        # recompiled there, which takes minutes and a lot of memory on a small plan.
        config.target = "x86_64-unknown-linux-gnu"
        for feature in BASELINE_X86_FEATURES:
            config.cranelift_flag_enable(feature)
    # One compile thread: on a small plan, parallel threads only add memory, not speed.
    config.parallel_compilation = os.getenv("WASM_PARALLEL_COMPILE", "1") != "0"
    return config


def make_engine() -> wasmtime.Engine:
    engine = wasmtime.Engine(_engine_config())
    if not engine.ptr():  # the C API returns no engine, without a message, for a bad setting
        raise RuntimeError("Wasmtime rejected the sandbox settings")
    return engine


def _run_in_big_stack_thread(fn):
    """Run fn in a thread with a 64 MB stack: WebAssembly frames live on the native stack."""
    box = {}

    def target():
        try:
            box["value"] = fn()
        except BaseException as exc:  # handed back to the caller
            box["error"] = exc

    old = threading.stack_size(64 << 20)
    try:
        thread = threading.Thread(target=target, daemon=True)
        thread.start()
    finally:
        threading.stack_size(old)
    thread.join()
    if "error" in box:
        raise box["error"]
    return box.get("value")


class _Output:
    """Collects a program's stdout into a file, up to the output limit.

    Going over the limit stops the program at once (like the file-size limit natively),
    instead of letting it keep printing into a closed stream until its time runs out."""

    def __init__(self, path: Path, stop):
        self.file = open(path, "wb")
        self.size = 0
        self.exceeded = False
        self.stop = stop

    def write(self, data: bytes) -> int:
        if self.size + len(data) > OUTPUT_LIMIT_BYTES:
            room = OUTPUT_LIMIT_BYTES - self.size
            if room > 0:
                self.file.write(data[:room])
                self.size += room
            if not self.exceeded:
                self.exceeded = True
                self.stop()
            return -1  # the program sees a write error
        self.file.write(data)
        self.size += len(data)
        return len(data)


class _Tail:
    """Keeps the last few kilobytes a program printed to stderr."""

    def __init__(self):
        self.data = b""

    def write(self, data: bytes) -> int:
        self.data = (self.data + data)[-STDERR_TAIL_BYTES:]
        return len(data)

    def text(self) -> str:
        lines = self.data.decode(errors="replace").splitlines()
        return "\n".join(line for line in lines if not line.startswith(PYTHON_NOISE))


class WasmRunner:
    """Compiles and runs submissions in the WebAssembly sandbox. Same results as harness.py."""

    def __init__(self, zig: str, python_home: str, cache_dir: str, max_memory_mb: int):
        self.zig = zig or find_zig()
        self.python_home = Path(python_home)
        self.cache = Path(cache_dir)
        self.build = self.cache / "build"
        self.zig_cache = self.cache / "zig"
        self.max_memory_mb = max_memory_mb
        self.engine = make_engine()
        self._lock = threading.RLock()  # one compile or run at a time keeps memory use predictable
        self._prepared = False
        self._can_drop_privileges = True
        self._python = None
        self._modules: OrderedDict[str, wasmtime.Module] = OrderedDict()
        threading.Thread(target=self._tick, daemon=True, name="wasm-epoch").start()

    @classmethod
    def from_settings(cls) -> "WasmRunner":
        from ..config import settings

        return cls(settings.wasm_zig, settings.wasm_python_home, settings.wasm_cache_dir, settings.wasm_max_memory_mb)

    def _tick(self) -> None:
        while True:
            time.sleep(EPOCH_TICK_S)
            self.engine.increment_epoch()

    # ----- one-time preparation -----

    def _compiler_env(self) -> dict:
        return {
            "PATH": "/usr/bin:/bin",
            "HOME": str(self.zig_cache),
            "ZIG_GLOBAL_CACHE_DIR": str(self.zig_cache),
            "ZIG_LOCAL_CACHE_DIR": str(self.zig_cache),
        }

    def _compile(self, args: list[str], cwd: Path) -> tuple[bool, str]:
        """Run the compiler as the sandbox user, with limits. Returns (ok, messages)."""
        def start():
            drop = self._can_drop_privileges
            return subprocess.Popen(
                [self.zig, *args],
                cwd=cwd,
                env=self._compiler_env(),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                preexec_fn=lambda: _limit_compiler(drop),
                start_new_session=True,  # so a timeout can stop the compiler and its helpers
            )

        try:
            proc = start()
        except subprocess.SubprocessError:
            if not self._can_drop_privileges:
                raise
            # Some hosts run containers without the right to switch users. The source
            # checks (check_source) still apply; say so loudly in the logs.
            log.warning("cannot switch the compiler to 'nobody' on this host; relying on source checks only")
            self._can_drop_privileges = False
            proc = start()
        try:
            out, _ = proc.communicate(timeout=COMPILE_WALL_S)
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGKILL)
            proc.communicate()
            return False, "Compilation took too long."
        text = out.decode(errors="replace").replace(f"{cwd}/", "")
        if proc.returncode < 0:
            text += "\nThe compiler was stopped (it used too much CPU time or memory)."
        return proc.returncode == 0, text[-4000:]

    def _stamp(self) -> str:
        parts = [self.zig, " ".join(CXX_FLAGS), " ".join(C_FLAGS)]
        for name in ("shim.cpp", "include/bits/stdc++.h"):
            parts.append((FILES / name).read_text())
        return hashlib.sha256("\n".join(parts).encode()).hexdigest()

    def prepare(self) -> None:
        """Build the C/C++ support files once: the shim, the precompiled header, libc and libc++."""
        with self._lock:
            if self._prepared:
                return
            stamp_file = self.build / "stamp"
            stamp = self._stamp()
            if not (stamp_file.exists() and stamp_file.read_text() == stamp):
                self._build_support()
                stamp_file.write_text(stamp)
            self._prepared = True

    def _build_support(self) -> None:
        log.info("building WebAssembly C/C++ support files (once)")
        self.cache.mkdir(parents=True, exist_ok=True)
        _make_sandbox_owned(self.zig_cache)
        _make_sandbox_owned(self.build)
        for name in ("shim.cpp", "include/bits/stdc++.h"):
            target = self.build / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(FILES / name, target)
        if os.geteuid() == 0:
            for path in self.build.rglob("*"):
                os.chown(path, NOBODY, NOBODY)
        steps = [
            ["c++", *CXX_FLAGS, "-c", "-o", "shim.o", "shim.cpp"],
            ["c++", *CXX_FLAGS, "-x", "c++-header", "include/bits/stdc++.h", "-o", "stdcxx.pch"],
        ]
        for args in steps:
            ok, text = self._compile(args, self.build)
            if not ok:
                raise RuntimeError(f"could not build WebAssembly support files: {text}")
        # Compile one tiny program per language so Zig builds and caches libc and libc++ now.
        for language, source in (("c", "int main(void){return 0;}\n"), ("cpp", "int main(){}\n")):
            box = Path(tempfile.mkdtemp(prefix="warm-", dir=self.build))
            os.chmod(box, 0o777)
            try:
                (box / LANGUAGES[language]["source"]).write_text(source)
                ok, text = self._compile(self._compile_args(language), box)
                if not ok:
                    raise RuntimeError(f"could not build the {language} runtime: {text}")
            finally:
                shutil.rmtree(box, ignore_errors=True)

    def _compile_args(self, language: str) -> list[str]:
        if language == "cpp":
            return [
                "c++", *CXX_FLAGS,
                "-I", str(self.build / "include"),
                "-include-pch", str(self.build / "stdcxx.pch"),
                "-o", "main.wasm", "main.cpp", str(self.build / "shim.o"),
            ]
        return ["cc", *C_FLAGS, "-o", "main.wasm", "main.c", "-lm"]

    def _python_runtime(self) -> "_PythonRuntime":
        if self._python is None:
            self._python = _PythonRuntime(self.engine, self.python_home, self.cache)
        return self._python

    def prepare_all(self) -> None:
        self.prepare()
        self._python_runtime()

    def warm_up(self, work_dir: str) -> None:
        """Compile and run a tiny program in each language when the server starts, so the
        first real submission doesn't pay for loading Python or checking the compiler's
        cache. The timings show up in the server logs."""
        from .grader import run_once

        started = time.monotonic()
        for language, source in (("cpp", "#include <bits/stdc++.h>\nint main(){ std::cout << 1; }\n"),
                                 ("python", "print(1)\n")):
            outcome = run_once(self, language, source, "", 1000, 64, work_dir)
            log.warning("sandbox warm-up: %s -> %s %s", language, outcome.verdict, outcome.stderr[-200:])
        log.warning("WebAssembly sandbox ready in %.1f s", time.monotonic() - started)

    # ----- the Runner interface -----

    def compile(self, box: Path, language: str) -> dict:
        with self._lock:
            try:
                return self._compile_submission(box, language)
            finally:
                release_memory()

    def _compile_submission(self, box: Path, language: str) -> dict:
        if language == "python":
            run = self._execute_python(box, ["-c", PYTHON_SYNTAX_CHECK], 2000, 256)
            if run.get("internal_error"):
                return {"ok": False, "output": "The judge could not check this submission. Try again."}
            return {"ok": run["exit_code"] == 0, "output": run["stderr"][-4000:]}

        source = (box / LANGUAGES[language]["source"]).read_text(errors="replace")
        problem = check_source(source)
        if problem:
            return {"ok": False, "output": problem}
        self.prepare()
        ok, text = self._compile(self._compile_args(language), box)
        if not ok:
            return {"ok": False, "output": text}
        try:
            module = wasmtime.Module.from_file(self.engine, str(box / "main.wasm"))
        except wasmtime.WasmtimeError as exc:
            log.error("compiled program did not load: %s", exc)
            return {"ok": False, "output": "The compiled program could not be loaded."}
        self._modules[str(box)] = module
        while len(self._modules) > 4:
            self._modules.popitem(last=False)
        return {"ok": True, "output": text}

    def run(self, box: Path, language: str, time_limit_ms: int, memory_limit_mb: int) -> dict:
        with self._lock:
            try:
                if language == "python":
                    return self._execute_python(box, ["/box/main.py"], time_limit_ms, memory_limit_mb)
                module = self._modules.get(str(box))
                if module is None:
                    module = wasmtime.Module.from_file(self.engine, str(box / "main.wasm"))
                return self._execute_native(box, module, language, time_limit_ms, memory_limit_mb)
            finally:
                # The program's memory is gone once its store is closed; hand it back to the
                # system before the next compile, which needs room of its own.
                release_memory()

    # ----- running a program -----

    def _memory_bytes(self, memory_limit_mb: int) -> int:
        return min(memory_limit_mb, self.max_memory_mb) * 1024 * 1024

    def _new_store(self, fuel: int, time_limit_ms: int) -> wasmtime.Store:
        store = wasmtime.Store(self.engine)
        store.set_fuel(fuel)
        wall_s = max(MIN_WALL_S, time_limit_ms / 1000 * WALL_FACTOR)
        self._deadline_ticks = int(wall_s / EPOCH_TICK_S)
        store.set_epoch_deadline(self._deadline_ticks)
        return store

    def _interrupt(self) -> None:
        """Stop the running program: move the shared clock past its deadline.

        Only one program runs at a time (self._lock), so no other run is affected. A host
        callback must not touch the store itself while the program is inside it."""
        for _ in range(self._deadline_ticks + 1):
            self.engine.increment_epoch()

    @staticmethod
    def _no_sleeping(linker: wasmtime.Linker) -> None:
        """Replace poll_oneoff (sleep and waiting): a program that waits uses no fuel."""
        linker.allow_shadowing = True
        i32 = wasmtime.ValType.i32()
        linker.define_func(
            "wasi_snapshot_preview1", "poll_oneoff",
            wasmtime.FuncType([i32, i32, i32, i32], [i32]), lambda *_: ENOSYS,
        )

    def _execute_native(self, box: Path, module, language: str, time_limit_ms: int, memory_limit_mb: int) -> dict:
        memory_bytes = self._memory_bytes(memory_limit_mb)
        for export in module.exports:
            if isinstance(export.type, wasmtime.MemoryType) and export.type.limits.min * PAGE > memory_bytes:
                return _memory_exceeded("The program's fixed-size arrays are bigger than the memory limit.")
        rate = FUEL_PER_MS[language]
        store = self._new_store(time_limit_ms * rate, time_limit_ms)
        store.set_limits(memory_size=memory_bytes)
        linker = wasmtime.Linker(self.engine)
        linker.define_wasi()
        self._no_sleeping(linker)
        out, err = _Output(box / "output.txt", self._interrupt), _Tail()
        wasi = wasmtime.WasiConfig()
        wasi.argv = ["main"]
        wasi.stdin_file = str(box / "input.txt")
        wasi.stdout_custom = out.write
        wasi.stderr_custom = err.write
        store.set_wasi(wasi)

        def memory_kb(instance) -> int:
            memory = instance.exports(store).get("memory")
            return memory.data_len(store) // 1024 if memory else 0

        try:
            return self._start(store, linker, module, out, err, rate, time_limit_ms, memory_kb)
        finally:
            linker.close()
            store.close()  # frees the program's memory now, not whenever Python gets to it

    def _execute_python(self, box: Path, args: list[str], time_limit_ms: int, memory_limit_mb: int) -> dict:
        try:
            python = self._python_runtime()
        except Exception as exc:
            log.exception("the WebAssembly Python could not be loaded")
            return {"internal_error": f"Python is not available: {exc}"}
        memory_bytes = self._memory_bytes(memory_limit_mb)
        rate = FUEL_PER_MS["python"]
        store = self._new_store(time_limit_ms * rate, time_limit_ms)
        store.set_limits(memory_size=memory_bytes)
        linker = wasmtime.Linker(self.engine)
        linker.define_wasi()
        self._no_sleeping(linker)
        try:
            shared = python.link(self.engine, store, linker, memory_bytes)
        except MemoryError as exc:
            return _memory_exceeded(str(exc))
        out, err = _Output(box / "output.txt", self._interrupt), _Tail()
        wasi = wasmtime.WasiConfig()
        wasi.argv = ["python3", "-B", "-S", *args]
        # A fixed hash seed makes dict and set layouts, and so the fuel used, repeatable.
        wasi.env = [("PWD", "/box"), ("PYTHONHASHSEED", "0")]
        wasi.preopen_dir(str(python.lib), "/usr/local/lib", False)  # False = read-only
        wasi.preopen_dir(str(box), "/box", False)
        wasi.stdin_file = str(box / "input.txt") if (box / "input.txt").exists() else os.devnull
        wasi.stdout_custom = out.write
        wasi.stderr_custom = err.write
        store.set_wasi(wasi)
        try:
            return self._start(
                store, linker, python.module, out, err, rate, time_limit_ms,
                lambda _instance: (shared.data_len() if shared else 0) // 1024,
            )
        finally:
            linker.close()
            store.close()
            if shared is not None:
                shared.close()

    def _start(self, store, linker, module, out: _Output, err: _Tail, rate: int, time_limit_ms: int, memory_kb) -> dict:
        fuel = store.get_fuel()
        result = {"exit_code": 0, "signal": 0, "timed_out": False, "memory_exceeded": False}
        start = time.monotonic()
        instance = None
        try:
            try:
                instance = linker.instantiate(store, module)
            except (wasmtime.WasmtimeError, wasmtime.Trap) as exc:
                if "memory" in str(exc).lower() or "limit" in str(exc).lower():
                    return _memory_exceeded("The program needs more memory than the limit just to start.")
                raise
            entry = instance.exports(store)["_start"]
            _run_in_big_stack_thread(lambda: entry(store))
        except wasmtime.ExitTrap as exc:
            result["exit_code"] = exc.code
        except wasmtime.Trap as exc:
            code = exc.trap_code
            if out.exceeded:
                result["exit_code"] = 153  # stopped for printing too much
            elif code in (wasmtime.TrapCode.OUT_OF_FUEL, wasmtime.TrapCode.INTERRUPT):
                result["timed_out"] = True
                result["exit_code"] = 137
            else:
                result["exit_code"] = 134
                err.write(f"\nThe program crashed: {TRAP_REASONS.get(code, 'a WebAssembly error')}.\n".encode())
        finally:
            out.file.close()
        used = fuel - store.get_fuel()
        result.update(
            cpu_ms=used // rate,
            wall_ms=int((time.monotonic() - start) * 1000),
            memory_kb=memory_kb(instance) if instance is not None else 0,
            output_exceeded=out.exceeded,
            stderr=err.text()[-2000:],
            fuel=used,
        )
        if result["timed_out"]:
            result["cpu_ms"] = max(result["cpu_ms"], time_limit_ms + 1)
        return result


def _memory_exceeded(message: str) -> dict:
    return {
        "exit_code": 1, "signal": 0, "cpu_ms": 0, "wall_ms": 0, "memory_kb": 0,
        "timed_out": False, "output_exceeded": False, "memory_exceeded": True, "stderr": message,
    }


class _PythonRuntime:
    """CPython for WebAssembly, compiled to machine code once and cached on disk."""

    def __init__(self, engine: wasmtime.Engine, home: Path, cache: Path):
        self.wasm = home / "bin" / "python.wasm"
        self.lib = home / "lib"
        if not self.wasm.exists():
            raise FileNotFoundError(f"{self.wasm} is missing (see DEPLOY-FREE.md)")
        cache.mkdir(parents=True, exist_ok=True)
        digest = hashlib.sha256(self.wasm.read_bytes()).hexdigest()[:16]
        cached = cache / f"python-{digest}.cwasm"
        self.module = None
        if cached.exists():
            try:
                self.module = wasmtime.Module.deserialize_file(engine, str(cached))
            except wasmtime.WasmtimeError as exc:
                log.warning("cached Python build does not fit this machine (%s); compiling it again", exc)
        if self.module is None:
            log.warning("compiling the WebAssembly Python (once, can take a while)")
            started = time.monotonic()
            self.module = wasmtime.Module.from_file(engine, str(self.wasm))
            log.warning("compiled the WebAssembly Python in %.1f s", time.monotonic() - started)
            tmp = cached.with_suffix(".tmp")
            tmp.write_bytes(self.module.serialize())
            tmp.replace(cached)
        self.memory_type = None
        self.host_imports = []
        for imp in self.module.imports:
            if isinstance(imp.type, wasmtime.MemoryType):
                self.memory_type = imp.type
            elif imp.module != "wasi_snapshot_preview1":
                self.host_imports.append(imp)

    def link(self, engine: wasmtime.Engine, store: wasmtime.Store, linker: wasmtime.Linker, memory_bytes: int):
        """Give this run its memory and the few extra host functions the build asks for."""
        if self.memory_type is None:
            return None
        limits = self.memory_type.limits
        max_pages = min(limits.max or 65536, memory_bytes // PAGE)
        if max_pages < limits.min:
            raise MemoryError("The memory limit is too small for Python to start.")
        memory = wasmtime.SharedMemory(engine, wasmtime.MemoryType(wasmtime.Limits(limits.min, max_pages), shared=True))
        linker.define(store, "env", "memory", memory)

        def poke(address: int, value: int, size: int) -> None:
            base = ctypes.cast(memory.data_ptr(), ctypes.c_void_p).value
            ctypes.memmove(base + address, value.to_bytes(size, "little"), size)

        def answer(name: str, results: int):
            # The build's few extensions (processes, sockets, signals, threads) are refused,
            # except the harmless questions Python asks while starting up.
            if name == "fd_fdflags_get":
                return lambda fd, out: (poke(out, 0, 2), 0)[1]
            if name == "proc_signals_sizes_get":
                return lambda out: (poke(out, 0, 4), 0)[1]
            if name == "proc_id":
                return lambda out: (poke(out, 1, 4), 0)[1]
            if name in ("fd_fdflags_set",):
                return lambda *_: 0
            if name == "thread-spawn":
                return lambda *_: -1
            return (lambda *_: ENOSYS) if results else (lambda *_: None)

        for imp in self.host_imports:
            linker.define_func(imp.module, imp.name, imp.type, answer(imp.name, len(imp.type.results)))
        return memory


def main() -> None:
    parser = argparse.ArgumentParser(description="JudgeBox WebAssembly sandbox")
    parser.add_argument("command", choices=["prepare"])
    parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    started = time.monotonic()
    runner = WasmRunner.from_settings()
    runner.prepare_all()
    print(f"WebAssembly sandbox ready in {time.monotonic() - started:.1f} s ({runner.cache})")


if __name__ == "__main__":
    main()
