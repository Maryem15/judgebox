"""Everything a teacher or club lead needs, without touching code. Admins only."""

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..auth import admin_user
from ..config import settings
from ..contests import contest_state
from ..db import get_db
from ..jobs import enqueue_submission
from ..judge.verdicts import Verdict
from ..models import Contest, ContestProblem, Problem, Submission, TestCase, User, as_utc
from ..plagiarism import Entry, find_similar
from ..schemas import (
    AdminContest,
    AdminProblem,
    CaseIn,
    CaseOut,
    ContestIn,
    PlagiarismMatch,
    PlagiarismSide,
    ProblemCreate,
    ProblemFields,
    SubmissionDetail,
)
from .contests import get_contest
from .submissions import to_detail

router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(admin_user)])


# ---------- problems ----------

def get_problem(db: Session, slug: str) -> Problem:
    problem = db.scalar(select(Problem).where(Problem.slug == slug))
    if problem is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such problem")
    return problem


def admin_problem(p: Problem) -> AdminProblem:
    return AdminProblem(
        slug=p.slug,
        title=p.title,
        statement=p.statement,
        time_limit_ms=p.time_limit_ms,
        memory_limit_mb=p.memory_limit_mb,
        checker=p.checker,
        is_public=p.is_public,
        test_count=len(p.tests),
        sample_count=sum(t.is_sample for t in p.tests),
    )


@router.get("/problems", response_model=list[AdminProblem])
def all_problems(db: Session = Depends(get_db)):
    return [admin_problem(p) for p in db.scalars(select(Problem).order_by(Problem.id))]


@router.post("/problems", response_model=AdminProblem, status_code=status.HTTP_201_CREATED)
def create_problem(body: ProblemCreate, db: Session = Depends(get_db)):
    if db.scalar(select(Problem.id).where(Problem.slug == body.slug)):
        raise HTTPException(status.HTTP_409_CONFLICT, "A problem with that slug already exists")
    problem = Problem(**body.model_dump())
    db.add(problem)
    db.commit()
    db.refresh(problem)
    return admin_problem(problem)


@router.get("/problems/{slug}", response_model=AdminProblem)
def read_problem(slug: str, db: Session = Depends(get_db)):
    return admin_problem(get_problem(db, slug))


@router.put("/problems/{slug}", response_model=AdminProblem)
def update_problem(slug: str, body: ProblemFields, db: Session = Depends(get_db)):
    problem = get_problem(db, slug)
    for key, value in body.model_dump().items():
        setattr(problem, key, value)
    db.commit()
    return admin_problem(problem)


@router.get("/problems/{slug}/tests", response_model=list[CaseOut])
def list_tests(slug: str, db: Session = Depends(get_db)):
    return [
        CaseOut(id=t.id, position=t.position, input=t.input, expected_output=t.expected_output, is_sample=t.is_sample)
        for t in get_problem(db, slug).tests
    ]


@router.post("/problems/{slug}/tests", response_model=CaseOut, status_code=status.HTTP_201_CREATED)
def add_test(slug: str, body: CaseIn, db: Session = Depends(get_db)):
    if len(body.input.encode()) + len(body.expected_output.encode()) > settings.max_test_bytes:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "Tests are limited to 16 MB")
    problem = get_problem(db, slug)
    position = max((t.position for t in problem.tests), default=0) + 1
    test = TestCase(problem_id=problem.id, position=position, **body.model_dump())
    db.add(test)
    db.commit()
    return CaseOut(id=test.id, position=position, **body.model_dump())


@router.delete("/tests/{test_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_test(test_id: int, db: Session = Depends(get_db)):
    test = db.get(TestCase, test_id)
    if test is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such test")
    db.delete(test)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/problems/{slug}/rejudge")
def rejudge(slug: str, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    """After fixing a test, judge every submission to this problem again."""
    problem = get_problem(db, slug)
    submissions = list(db.scalars(select(Submission).where(Submission.problem_id == problem.id)))
    for s in submissions:
        s.status, s.verdict, s.time_ms, s.memory_kb, s.failed_test, s.message = "queued", None, None, None, None, None
    db.commit()
    for s in submissions:
        enqueue_submission(s.id, background_tasks)
    return {"queued": len(submissions)}


# ---------- contests ----------

def admin_contest(c: Contest) -> AdminContest:
    return AdminContest(
        slug=c.slug,
        title=c.title,
        description=c.description,
        starts_at=as_utc(c.starts_at),
        ends_at=as_utc(c.ends_at),
        problems=[{"label": cp.label, "problem_slug": cp.problem.slug} for cp in c.problems],
        state=contest_state(c),
    )


def build_contest_problems(db: Session, body: ContestIn) -> list[ContestProblem]:
    result = []
    for position, item in enumerate(body.problems, start=1):
        problem = db.scalar(select(Problem).where(Problem.slug == item.problem_slug))
        if problem is None:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, f"No problem with slug '{item.problem_slug}'")
        result.append(ContestProblem(problem_id=problem.id, label=item.label, position=position))
    return result


@router.get("/contests", response_model=list[AdminContest])
def all_contests(db: Session = Depends(get_db)):
    return [admin_contest(c) for c in db.scalars(select(Contest).order_by(Contest.starts_at.desc()))]


@router.post("/contests", response_model=AdminContest, status_code=status.HTTP_201_CREATED)
def create_contest(body: ContestIn, db: Session = Depends(get_db)):
    if db.scalar(select(Contest.id).where(Contest.slug == body.slug)):
        raise HTTPException(status.HTTP_409_CONFLICT, "A contest with that slug already exists")
    contest = Contest(
        slug=body.slug,
        title=body.title,
        description=body.description,
        starts_at=as_utc(body.starts_at),
        ends_at=as_utc(body.ends_at),
    )
    contest.problems = build_contest_problems(db, body)
    db.add(contest)
    db.commit()
    return admin_contest(contest)


@router.put("/contests/{slug}", response_model=AdminContest)
def update_contest(slug: str, body: ContestIn, db: Session = Depends(get_db)):
    contest = get_contest(db, slug)
    if body.slug != slug:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "A contest's slug can't be changed")
    new_problems = build_contest_problems(db, body)
    contest.title, contest.description = body.title, body.description
    contest.starts_at, contest.ends_at = as_utc(body.starts_at), as_utc(body.ends_at)
    contest.problems.clear()
    db.flush()  # delete the old rows first, or re-adding the same letters breaks the unique rule
    contest.problems = new_problems
    db.commit()
    return admin_contest(contest)


# ---------- plagiarism and code review ----------

@router.get("/plagiarism", response_model=list[PlagiarismMatch])
def plagiarism(problem: str, contest: str | None = None, threshold: float = 0.6, db: Session = Depends(get_db)):
    """Compare everyone's latest accepted solution to one problem."""
    target = get_problem(db, problem)
    query = (
        select(Submission, User.username)
        .join(User, User.id == Submission.user_id)
        .where(Submission.problem_id == target.id, Submission.verdict == Verdict.ACCEPTED.value)
        .order_by(Submission.id.desc())
    )
    if contest:
        query = query.where(Submission.contest_id == get_contest(db, contest).id)
    latest: dict[str, Entry] = {}
    for submission, username in db.execute(query):
        latest.setdefault(username, Entry(submission.id, username, submission.language, submission.source))
    return [
        PlagiarismMatch(
            similarity=m.similarity,
            a=PlagiarismSide(submission_id=m.a.submission_id, username=m.a.username),
            b=PlagiarismSide(submission_id=m.b.submission_id, username=m.b.username),
        )
        for m in find_similar(list(latest.values()), threshold)
    ]


@router.get("/submissions/{submission_id}", response_model=SubmissionDetail)
def any_submission(submission_id: int, db: Session = Depends(get_db)):
    submission = db.get(Submission, submission_id)
    if submission is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such submission")
    return to_detail(submission)


@router.get("/stats")
def stats(db: Session = Depends(get_db)):
    return {
        "users": db.scalar(select(func.count(User.id))),
        "problems": db.scalar(select(func.count(Problem.id))),
        "submissions": db.scalar(select(func.count(Submission.id))),
        "contests": db.scalar(select(func.count(Contest.id))),
    }
