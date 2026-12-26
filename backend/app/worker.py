"""The jobs a worker runs.

In production these run in a separate process started with `rq worker judge`.
The API never runs untrusted code itself; it only saves the work and queues its id.
"""

import logging
import threading
from collections import OrderedDict

from sqlalchemy import func, select

from .config import settings
from .db import SessionLocal
from .judge.grader import GradeResult, grade, run_once
from .judge.runner import get_runner
from .judge.verdicts import Verdict
from .models import Problem, Run, Submission, TestCase, utcnow

log = logging.getLogger(__name__)

TEST_CACHE_BYTES = 48 << 20
# PostgreSQL never reuses ids, so the id summary below always notices a changed test.
# SQLite can hand a deleted row's id to the next one, so local SQLite setups don't cache.
CACHE_TESTS = not settings.database_url.startswith("sqlite")
_test_cache: OrderedDict[int, tuple[tuple, list[tuple[str, str]]]] = OrderedDict()
_test_cache_lock = threading.Lock()


def load_tests(db, problem: Problem) -> list[tuple[str, str]]:
    """A problem's tests, kept in memory between submissions.

    Big test files are the bulk of database traffic (which hosted databases meter), so
    they are fetched once. A small summary query notices added or deleted tests."""
    if not CACHE_TESTS:
        return [(t.input, t.expected_output) for t in problem.tests]
    signature = tuple(
        db.execute(
            select(
                func.count(TestCase.id),
                func.max(TestCase.id),
                func.sum(TestCase.id),
                func.sum(func.length(TestCase.input) + func.length(TestCase.expected_output)),
            ).where(TestCase.problem_id == problem.id)
        ).one()
    )
    with _test_cache_lock:
        cached = _test_cache.get(problem.id)
        if cached and cached[0] == signature:
            _test_cache.move_to_end(problem.id)
            return cached[1]

    tests = [(t.input, t.expected_output) for t in problem.tests]
    size = sum(len(i) + len(e) for i, e in tests)
    if size <= TEST_CACHE_BYTES // 2:
        with _test_cache_lock:
            _test_cache[problem.id] = (signature, tests)
            while sum(sum(len(i) + len(e) for i, e in t) for _, t in _test_cache.values()) > TEST_CACHE_BYTES:
                _test_cache.popitem(last=False)
    return tests


def judge_submission(submission_id: int) -> None:
    with SessionLocal() as db:
        submission = db.get(Submission, submission_id)
        if submission is None or submission.status == "done":
            return  # safe to retry: a finished submission is never judged twice
        submission.status = "running"
        db.commit()

        problem = submission.problem
        tests = load_tests(db, problem)
        try:
            runner = get_runner(settings.runner, settings.sandbox_image)
            result = grade(
                runner,
                submission.language,
                submission.source,
                tests,
                problem.time_limit_ms,
                problem.memory_limit_mb,
                settings.work_dir,
                problem.checker,
            )
        except Exception:
            log.exception("judging submission %s failed", submission_id)
            result = GradeResult(Verdict.INTERNAL_ERROR, message="The judge hit an error. Please resubmit.")

        submission.verdict = result.verdict.value
        submission.time_ms = result.time_ms
        submission.memory_kb = result.memory_kb
        submission.failed_test = result.failed_test
        submission.message = result.message or None
        submission.status = "done"
        submission.judged_at = utcnow()
        db.commit()


def execute_run(run_id: int) -> None:
    with SessionLocal() as db:
        run = db.get(Run, run_id)
        if run is None or run.status == "done":
            return
        run.status = "running"
        db.commit()
        try:
            runner = get_runner(settings.runner, settings.sandbox_image)
            outcome = run_once(
                runner, run.language, run.source, run.input, run.time_limit_ms, run.memory_limit_mb, settings.work_dir
            )
            run.verdict, run.output, run.stderr = outcome.verdict, outcome.output, outcome.stderr
            run.time_ms, run.memory_kb = outcome.time_ms, outcome.memory_kb
        except Exception:
            log.exception("run %s failed", run_id)
            run.verdict, run.stderr = Verdict.INTERNAL_ERROR.value, "The judge hit an error. Try again."
        run.status = "done"
        db.commit()


def unfinished_work() -> tuple[list[int], list[int]]:
    """Submissions and runs that were waiting or being judged when the server last stopped."""
    with SessionLocal() as db:
        submissions = db.scalars(select(Submission.id).where(Submission.status != "done").order_by(Submission.id)).all()
        runs = db.scalars(select(Run.id).where(Run.status != "done").order_by(Run.id)).all()
    return list(submissions), list(runs)


def finish_work(submission_ids: list[int], run_ids: list[int]) -> None:
    """Judge leftovers after a restart. In inline mode the work lived in the server's memory,
    so a restart (a new deploy, or a small plan running out of memory) would otherwise leave
    it stuck on "judging" forever. Both jobs are safe to run again."""
    for submission_id in submission_ids:
        judge_submission(submission_id)
    for run_id in run_ids:
        execute_run(run_id)
