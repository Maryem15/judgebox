"""Turn compile and run results into a verdict (for submissions) or an output (for the Run button)."""

from __future__ import annotations

import os
import shutil
import signal
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from .harness import LANGUAGES
from .runner import Runner
from .verdicts import Verdict, outputs_match

MEMORY_ERROR_MARKERS = ("MemoryError", "std::bad_alloc")
RUN_OUTPUT_LIMIT = 64 * 1024  # how much output the Run button shows


@dataclass
class GradeResult:
    verdict: Verdict
    time_ms: int = 0
    memory_kb: int = 0
    failed_test: int | None = None
    message: str = ""


@dataclass
class RunOutcome:
    verdict: str  # "OK", or the limit verdict that stopped the program
    output: str = ""
    stderr: str = ""
    time_ms: int = 0
    memory_kb: int = 0


@contextmanager
def make_box(work_dir: str) -> Iterator[Path]:
    """A temporary folder for one submission, always deleted afterwards."""
    os.makedirs(work_dir, exist_ok=True)
    box = Path(tempfile.mkdtemp(prefix="box-", dir=work_dir))
    os.chmod(box, 0o777)  # the sandbox user ("nobody") must be able to write here
    try:
        yield box
    finally:
        shutil.rmtree(box, ignore_errors=True)


def limit_verdict(run: dict, time_limit_ms: int, memory_limit_mb: int) -> Verdict | None:
    """Why the program was stopped, or None if it finished normally.

    Order matters: a program killed for using too much CPU also has a non-zero exit code,
    so the limit checks come before the runtime-error check."""
    if run.get("internal_error"):
        return Verdict.INTERNAL_ERROR
    if run.get("oom_killed") or run.get("memory_exceeded"):
        return Verdict.MEMORY_LIMIT
    if run.get("timed_out") or run.get("cpu_ms", 0) > time_limit_ms or run.get("signal") == signal.SIGXCPU:
        return Verdict.TIME_LIMIT
    if run.get("output_exceeded"):
        return Verdict.OUTPUT_LIMIT
    stderr = run.get("stderr", "")
    if run.get("memory_kb", 0) > memory_limit_mb * 1024 or any(m in stderr for m in MEMORY_ERROR_MARKERS):
        return Verdict.MEMORY_LIMIT
    if run.get("exit_code", 0) != 0:
        return Verdict.RUNTIME_ERROR
    return None


def classify(
    run: dict, actual: str, expected: str, time_limit_ms: int, memory_limit_mb: int, checker: str = "exact"
) -> Verdict:
    stopped = limit_verdict(run, time_limit_ms, memory_limit_mb)
    if stopped is not None:
        return stopped
    return Verdict.ACCEPTED if outputs_match(actual, expected, checker) else Verdict.WRONG_ANSWER


def _read_output(box: Path) -> str:
    output_file = box / "output.txt"
    return output_file.read_text(errors="replace") if output_file.exists() else ""


def grade(
    runner: Runner,
    language: str,
    source: str,
    tests: list[tuple[str, str]],
    time_limit_ms: int,
    memory_limit_mb: int,
    work_dir: str,
    checker: str = "exact",
) -> GradeResult:
    """Compile once, then run the tests in order and stop at the first failure."""
    if language not in LANGUAGES:
        return GradeResult(Verdict.INTERNAL_ERROR, message=f"Unknown language: {language}")

    with make_box(work_dir) as box:
        (box / LANGUAGES[language]["source"]).write_text(source)
        compiled = runner.compile(box, language)
        if not compiled.get("ok"):
            return GradeResult(Verdict.COMPILE_ERROR, message=compiled.get("output", ""))

        max_time = max_memory = 0
        for number, (test_input, expected) in enumerate(tests, start=1):
            (box / "input.txt").write_text(test_input)
            run = runner.run(box, language, time_limit_ms, memory_limit_mb)
            max_time = max(max_time, run.get("cpu_ms", 0))
            max_memory = max(max_memory, run.get("memory_kb", 0))
            verdict = classify(run, _read_output(box), expected, time_limit_ms, memory_limit_mb, checker)
            if verdict is not Verdict.ACCEPTED:
                message = run.get("stderr", "")[-1000:] if verdict is Verdict.RUNTIME_ERROR else ""
                return GradeResult(verdict, max_time, max_memory, failed_test=number, message=message)

        return GradeResult(Verdict.ACCEPTED, max_time, max_memory)


def run_once(
    runner: Runner,
    language: str,
    source: str,
    stdin: str,
    time_limit_ms: int,
    memory_limit_mb: int,
    work_dir: str,
) -> RunOutcome:
    """The Run button: compile, run once on the given input, return what it printed."""
    if language not in LANGUAGES:
        return RunOutcome(Verdict.INTERNAL_ERROR.value, stderr=f"Unknown language: {language}")

    with make_box(work_dir) as box:
        (box / LANGUAGES[language]["source"]).write_text(source)
        compiled = runner.compile(box, language)
        if not compiled.get("ok"):
            return RunOutcome(Verdict.COMPILE_ERROR.value, stderr=compiled.get("output", ""))

        (box / "input.txt").write_text(stdin)
        run = runner.run(box, language, time_limit_ms, memory_limit_mb)
        stopped = limit_verdict(run, time_limit_ms, memory_limit_mb)
        return RunOutcome(
            verdict=stopped.value if stopped else "OK",
            output=_read_output(box)[:RUN_OUTPUT_LIMIT],
            stderr=run.get("stderr", run.get("internal_error", ""))[-2000:],
            time_ms=run.get("cpu_ms", 0),
            memory_kb=run.get("memory_kb", 0),
        )
