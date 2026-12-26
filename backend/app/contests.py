"""Contest rules: who can see which problem, and the ICPC-style leaderboard."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from .auth import is_admin
from .judge.verdicts import Verdict
from .models import Contest, ContestProblem, Problem, User, as_utc, utcnow

PENALTY_MINUTES = 20  # added for every wrong try before a problem is solved
# A compile error or a judge error is not the contestant's wrong answer, so it costs nothing.
NOT_PENALISED = {Verdict.COMPILE_ERROR.value, Verdict.INTERNAL_ERROR.value}


def contest_state(contest: Contest, now: datetime | None = None) -> str:
    now = now or utcnow()
    if now < as_utc(contest.starts_at):
        return "upcoming"
    if now < as_utc(contest.ends_at):
        return "running"
    return "ended"


def can_view_problem(db: Session, problem: Problem, user: User | None) -> bool:
    """Public problems: everyone. Hidden ones: admins, or anyone once a contest using it starts."""
    if problem.is_public or is_admin(user):
        return True
    started = db.scalar(
        select(ContestProblem.id)
        .join(Contest)
        .where(ContestProblem.problem_id == problem.id, Contest.starts_at <= utcnow())
        .limit(1)
    )
    return started is not None


@dataclass
class Attempt:
    username: str
    label: str
    verdict: str | None
    created_at: datetime


@dataclass
class Cell:
    solved: bool = False
    tries: int = 0  # wrong tries (before the solve, if solved)
    minute: int | None = None  # minutes from the start to the first accepted submission


@dataclass
class Row:
    username: str
    cells: dict[str, Cell] = field(default_factory=dict)
    rank: int = 0

    @property
    def solved(self) -> int:
        return sum(c.solved for c in self.cells.values())

    @property
    def penalty(self) -> int:
        return sum(c.minute + PENALTY_MINUTES * c.tries for c in self.cells.values() if c.solved)

    @property
    def last_solve(self) -> int:
        return max((c.minute for c in self.cells.values() if c.solved), default=0)


def compute_leaderboard(starts_at: datetime, labels: list[str], attempts: list[Attempt]) -> list[Row]:
    """ICPC rules: more problems solved ranks higher; ties are broken by lower penalty time.
    Penalty = minutes to each first solve + 20 minutes for every wrong try before it."""
    starts_at = as_utc(starts_at)
    rows: dict[str, Row] = {}
    for attempt in sorted(attempts, key=lambda a: as_utc(a.created_at)):
        if attempt.verdict is None or attempt.verdict in NOT_PENALISED or attempt.label not in labels:
            continue  # still being judged, or not the contestant's fault
        row = rows.setdefault(attempt.username, Row(attempt.username))
        cell = row.cells.setdefault(attempt.label, Cell())
        if cell.solved:
            continue  # submissions after the first solve don't change anything
        if attempt.verdict == Verdict.ACCEPTED.value:
            cell.solved = True
            cell.minute = int((as_utc(attempt.created_at) - starts_at).total_seconds() // 60)
        else:
            cell.tries += 1

    ordered = sorted(rows.values(), key=lambda r: (-r.solved, r.penalty, r.last_solve, r.username))
    for i, row in enumerate(ordered):
        tied = i > 0 and (row.solved, row.penalty) == (ordered[i - 1].solved, ordered[i - 1].penalty)
        row.rank = ordered[i - 1].rank if tied else i + 1
    return ordered
