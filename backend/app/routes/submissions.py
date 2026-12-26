from datetime import timedelta

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..auth import current_user, is_admin
from ..config import settings
from ..contests import contest_state
from ..db import get_db
from ..jobs import enqueue_run, enqueue_submission
from ..models import Contest, Problem, Run, Submission, User, as_utc, utcnow
from ..schemas import RunCreate, RunOut, SubmissionCreate, SubmissionDetail, SubmissionOut
from .problems import get_visible_problem

router = APIRouter(prefix="/api", tags=["submissions"])


def to_out(s: Submission) -> SubmissionOut:
    return SubmissionOut(
        id=s.id,
        problem_slug=s.problem.slug,
        language=s.language,
        status=s.status,
        verdict=s.verdict,
        time_ms=s.time_ms,
        memory_kb=s.memory_kb,
        failed_test=s.failed_test,
        message=s.message,
        contest_slug=s.contest.slug if s.contest else None,
        created_at=as_utc(s.created_at),
    )


def to_detail(s: Submission) -> SubmissionDetail:
    return SubmissionDetail(**to_out(s).model_dump(), username=s.user.username, source=s.source)


def check_rate_limit(db: Session, user: User) -> None:
    """Stops one person from flooding the judge. Counts submissions and runs together."""
    since = utcnow() - timedelta(minutes=1)
    recent = db.scalar(
        select(func.count(Submission.id)).where(Submission.user_id == user.id, Submission.created_at >= since)
    ) + db.scalar(select(func.count(Run.id)).where(Run.user_id == user.id, Run.created_at >= since))
    if recent >= settings.submit_rate_per_minute:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            f"Slow down: at most {settings.submit_rate_per_minute} submissions or runs per minute.",
        )


def check_source_size(source: str) -> None:
    if len(source.encode()) > settings.max_source_bytes:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "Code is larger than 64 KB")


@router.post("/submissions", response_model=SubmissionOut, status_code=status.HTTP_202_ACCEPTED)
def create_submission(
    body: SubmissionCreate,
    background_tasks: BackgroundTasks,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    """Save the code and queue it. Returns 202 at once: judging happens in a worker,
    so a slow submission never blocks the API."""
    check_source_size(body.source)
    problem = get_visible_problem(db, body.problem_slug, user)

    contest_id = None
    if body.contest_slug:
        contest = db.scalar(select(Contest).where(Contest.slug == body.contest_slug))
        if contest is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "No such contest")
        if all(cp.problem_id != problem.id for cp in contest.problems):
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "That problem isn't in this contest")
        state = contest_state(contest)
        if state == "upcoming" and not is_admin(user):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "The contest hasn't started yet")
        if state == "running":
            contest_id = contest.id  # counts for the leaderboard; after the end it is practice

    check_rate_limit(db, user)
    submission = Submission(
        user_id=user.id, problem_id=problem.id, contest_id=contest_id, language=body.language, source=body.source
    )
    db.add(submission)
    db.commit()
    db.refresh(submission)
    enqueue_submission(submission.id, background_tasks)
    return to_out(submission)


@router.get("/submissions/{submission_id}", response_model=SubmissionDetail)
def get_submission(submission_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    submission = db.get(Submission, submission_id)
    if submission is None or (submission.user_id != user.id and not is_admin(user)):
        # 404 rather than 403, so nobody can probe which submission ids exist.
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such submission")
    return to_detail(submission)


@router.get("/submissions", response_model=list[SubmissionOut])
def my_submissions(
    problem: str | None = None,
    contest: str | None = None,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    query = select(Submission).where(Submission.user_id == user.id)
    if problem:
        query = query.join(Problem, Problem.id == Submission.problem_id).where(Problem.slug == problem)
    if contest:
        query = query.join(Contest, Contest.id == Submission.contest_id).where(Contest.slug == contest)
    rows = db.scalars(query.order_by(Submission.id.desc()).limit(50))
    return [to_out(s) for s in rows]


@router.post("/runs", response_model=RunOut, status_code=status.HTTP_202_ACCEPTED)
def create_run(
    body: RunCreate,
    background_tasks: BackgroundTasks,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    """The Run button. Runs go through the same queue and sandbox as submissions."""
    check_source_size(body.source)
    time_limit, memory_limit = settings.run_time_limit_ms, settings.run_memory_limit_mb
    if body.problem_slug:
        problem = get_visible_problem(db, body.problem_slug, user)
        time_limit, memory_limit = problem.time_limit_ms, problem.memory_limit_mb
    check_rate_limit(db, user)

    run = Run(
        user_id=user.id,
        language=body.language,
        source=body.source,
        input=body.input,
        time_limit_ms=time_limit,
        memory_limit_mb=memory_limit,
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    enqueue_run(run.id, background_tasks)
    return run


@router.get("/runs/{run_id}", response_model=RunOut)
def get_run(run_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    run = db.get(Run, run_id)
    if run is None or run.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such run")
    return run
