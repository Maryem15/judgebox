from dataclasses import asdict

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import is_admin, optional_user
from ..contests import Attempt, compute_leaderboard, contest_state
from ..db import get_db
from ..models import Contest, Submission, User, as_utc, utcnow
from ..schemas import (
    ContestDetail,
    ContestProblemOut,
    ContestSummary,
    Leaderboard,
    LeaderboardCell,
    LeaderboardRow,
)

router = APIRouter(prefix="/api/contests", tags=["contests"])


def get_contest(db: Session, slug: str) -> Contest:
    contest = db.scalar(select(Contest).where(Contest.slug == slug))
    if contest is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such contest")
    return contest


def summary(contest: Contest) -> ContestSummary:
    return ContestSummary(
        slug=contest.slug,
        title=contest.title,
        starts_at=as_utc(contest.starts_at),
        ends_at=as_utc(contest.ends_at),
        state=contest_state(contest),
    )


@router.get("", response_model=list[ContestSummary])
def list_contests(db: Session = Depends(get_db)):
    return [summary(c) for c in db.scalars(select(Contest).order_by(Contest.starts_at.desc()))]


@router.get("/{slug}", response_model=ContestDetail)
def contest_detail(slug: str, user: User | None = Depends(optional_user), db: Session = Depends(get_db)):
    contest = get_contest(db, slug)
    base = summary(contest)
    # The problems stay secret until the start (admins can always see them).
    show = base.state != "upcoming" or is_admin(user)
    problems = [
        ContestProblemOut(label=cp.label, slug=cp.problem.slug, title=cp.problem.title) for cp in contest.problems
    ]
    return ContestDetail(**base.model_dump(), description=contest.description, now=utcnow(), problems=problems if show else [])


@router.get("/{slug}/leaderboard", response_model=Leaderboard)
def leaderboard(slug: str, db: Session = Depends(get_db)):
    contest = get_contest(db, slug)
    labels = [cp.label for cp in contest.problems]
    label_of = {cp.problem_id: cp.label for cp in contest.problems}
    rows = db.execute(
        select(User.username, Submission.problem_id, Submission.verdict, Submission.created_at)
        .join(User, User.id == Submission.user_id)
        .where(Submission.contest_id == contest.id)
    )
    attempts = [Attempt(name, label_of.get(pid, ""), verdict, created) for name, pid, verdict, created in rows]
    board = compute_leaderboard(contest.starts_at, labels, attempts)
    return Leaderboard(
        labels=labels,
        rows=[
            LeaderboardRow(
                rank=r.rank,
                username=r.username,
                solved=r.solved,
                penalty=r.penalty,
                cells={label: LeaderboardCell(**asdict(cell)) for label, cell in r.cells.items()},
            )
            for r in board
        ],
    )
