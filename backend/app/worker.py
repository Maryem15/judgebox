"""The jobs a worker runs.

In production these run in a separate process started with `rq worker judge`.
The API never runs untrusted code itself; it only saves the work and queues its id.
"""

import logging

from .config import settings
from .db import SessionLocal
from .judge.grader import GradeResult, grade, run_once
from .judge.runner import get_runner
from .judge.verdicts import Verdict
from .models import Run, Submission, utcnow

log = logging.getLogger(__name__)


def judge_submission(submission_id: int) -> None:
    with SessionLocal() as db:
        submission = db.get(Submission, submission_id)
        if submission is None or submission.status == "done":
            return  # safe to retry: a finished submission is never judged twice
        submission.status = "running"
        db.commit()

        problem = submission.problem
        tests = [(t.input, t.expected_output) for t in problem.tests]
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
