"""Hand work to whoever runs it: a Redis queue in production, a background task locally."""

from collections.abc import Callable
from functools import lru_cache

from fastapi import BackgroundTasks

from .config import settings
from .worker import execute_run, judge_submission

QUEUE_NAME = "judge"


@lru_cache(maxsize=1)
def get_queue():
    from redis import Redis
    from rq import Queue

    return Queue(QUEUE_NAME, connection=Redis.from_url(settings.redis_url))


def _enqueue(job_path: str, job: Callable[[int], None], item_id: int, background_tasks: BackgroundTasks) -> None:
    if settings.queue_mode == "rq":
        from rq import Retry

        # If a worker crashes mid-job, RQ retries; the jobs are safe to run twice.
        get_queue().enqueue(job_path, item_id, job_timeout=300, retry=Retry(max=2))
    else:
        background_tasks.add_task(job, item_id)


def enqueue_submission(submission_id: int, background_tasks: BackgroundTasks) -> None:
    _enqueue("app.worker.judge_submission", judge_submission, submission_id, background_tasks)


def enqueue_run(run_id: int, background_tasks: BackgroundTasks) -> None:
    _enqueue("app.worker.execute_run", execute_run, run_id, background_tasks)
