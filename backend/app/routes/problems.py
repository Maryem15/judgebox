from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import optional_user
from ..contests import can_view_problem
from ..db import get_db
from ..judge.verdicts import Verdict
from ..models import Problem, Submission, User
from ..schemas import ProblemDetail, ProblemSummary, SampleTest

router = APIRouter(prefix="/api/problems", tags=["problems"])


def get_visible_problem(db: Session, slug: str, user: User | None) -> Problem:
    problem = db.scalar(select(Problem).where(Problem.slug == slug))
    if problem is None or not can_view_problem(db, problem, user):
        # 404 for hidden problems too, so nobody learns what an upcoming contest contains.
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such problem")
    return problem


def solved_problem_ids(db: Session, user: User | None) -> set[int]:
    if user is None:
        return set()
    query = select(Submission.problem_id).where(
        Submission.user_id == user.id, Submission.verdict == Verdict.ACCEPTED.value
    )
    return set(db.scalars(query.distinct()))


@router.get("", response_model=list[ProblemSummary])
def list_problems(user: User | None = Depends(optional_user), db: Session = Depends(get_db)):
    solved = solved_problem_ids(db, user)
    problems = db.scalars(select(Problem).where(Problem.is_public).order_by(Problem.id))
    return [
        ProblemSummary(
            slug=p.slug,
            title=p.title,
            time_limit_ms=p.time_limit_ms,
            memory_limit_mb=p.memory_limit_mb,
            solved=p.id in solved,
        )
        for p in problems
    ]


@router.get("/{slug}", response_model=ProblemDetail)
def get_problem(slug: str, user: User | None = Depends(optional_user), db: Session = Depends(get_db)):
    problem = get_visible_problem(db, slug, user)
    return ProblemDetail(
        slug=problem.slug,
        title=problem.title,
        statement=problem.statement,
        time_limit_ms=problem.time_limit_ms,
        memory_limit_mb=problem.memory_limit_mb,
        checker=problem.checker,
        samples=[SampleTest(input=t.input, expected_output=t.expected_output) for t in problem.tests if t.is_sample],
    )
