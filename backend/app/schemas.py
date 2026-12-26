"""The shapes of requests and responses. FastAPI checks every request against these."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Language = Literal["cpp", "c", "python"]
Checker = Literal["exact", "float"]
SLUG = r"^[a-z0-9][a-z0-9-]{1,63}$"


# ---------- accounts ----------

class Credentials(BaseModel):
    username: str = Field(min_length=3, max_length=32, pattern=r"^[A-Za-z0-9_]+$")
    password: str = Field(min_length=8, max_length=128)


class Registration(Credentials):
    invite_code: str = ""


class Login(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=128)


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class Me(BaseModel):
    username: str
    is_admin: bool


class PublicConfig(BaseModel):
    signup_code_required: bool
    languages: list[str]
    submit_rate_per_minute: int
    sandbox: str  # "docker", "wasm" or "local"
    memory_cap_mb: int  # the most memory any program gets on this server (0 = no cap)


# ---------- problems ----------

class ProblemSummary(BaseModel):
    slug: str
    title: str
    time_limit_ms: int
    memory_limit_mb: int
    solved: bool = False


class SampleTest(BaseModel):
    input: str
    expected_output: str


class ProblemDetail(BaseModel):
    slug: str
    title: str
    statement: str
    time_limit_ms: int
    memory_limit_mb: int
    checker: str
    samples: list[SampleTest]


# ---------- submissions and runs ----------

class SubmissionCreate(BaseModel):
    problem_slug: str
    language: Language
    source: str = Field(min_length=1)
    contest_slug: str | None = None


class SubmissionOut(BaseModel):
    id: int
    problem_slug: str
    language: str
    status: str
    verdict: str | None
    time_ms: int | None
    memory_kb: int | None
    failed_test: int | None
    message: str | None
    contest_slug: str | None
    created_at: datetime


class SubmissionDetail(SubmissionOut):
    username: str
    source: str


class RunCreate(BaseModel):
    language: Language
    source: str = Field(min_length=1)
    input: str = Field(default="", max_length=1024 * 1024)
    problem_slug: str | None = None  # use that problem's time and memory limits


class RunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    status: str
    verdict: str | None
    output: str | None
    stderr: str | None
    time_ms: int | None
    memory_kb: int | None


# ---------- contests ----------

class ContestSummary(BaseModel):
    slug: str
    title: str
    starts_at: datetime
    ends_at: datetime
    state: Literal["upcoming", "running", "ended"]


class ContestProblemOut(BaseModel):
    label: str
    slug: str
    title: str


class ContestDetail(ContestSummary):
    description: str
    now: datetime  # server time, so the countdown is right even if the visitor's clock is off
    problems: list[ContestProblemOut]


class LeaderboardCell(BaseModel):
    solved: bool
    tries: int
    minute: int | None


class LeaderboardRow(BaseModel):
    rank: int
    username: str
    solved: int
    penalty: int
    cells: dict[str, LeaderboardCell]


class Leaderboard(BaseModel):
    labels: list[str]
    rows: list[LeaderboardRow]


# ---------- admin ----------

class ProblemFields(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    statement: str = Field(min_length=1, max_length=100_000)
    time_limit_ms: int = Field(default=1000, ge=100, le=10_000)
    memory_limit_mb: int = Field(default=256, ge=16, le=1024)
    checker: Checker = "exact"
    is_public: bool = True


class ProblemCreate(ProblemFields):
    slug: str = Field(pattern=SLUG)


class AdminProblem(ProblemCreate):
    test_count: int
    sample_count: int


class CaseIn(BaseModel):
    input: str
    expected_output: str
    is_sample: bool = False


class CaseOut(CaseIn):
    id: int
    position: int


class ContestProblemIn(BaseModel):
    label: str = Field(pattern=r"^[A-Z][0-9]?$")
    problem_slug: str


class ContestIn(BaseModel):
    slug: str = Field(pattern=SLUG)
    title: str = Field(min_length=1, max_length=200)
    description: str = ""
    starts_at: datetime
    ends_at: datetime
    problems: list[ContestProblemIn] = []

    @model_validator(mode="after")
    def check_times_and_labels(self):
        if self.starts_at.tzinfo is None or self.ends_at.tzinfo is None:
            raise ValueError("Times must include a time zone")
        if self.ends_at <= self.starts_at:
            raise ValueError("The contest must end after it starts")
        labels = [p.label for p in self.problems]
        slugs = [p.problem_slug for p in self.problems]
        if len(set(labels)) != len(labels) or len(set(slugs)) != len(slugs):
            raise ValueError("Each letter and each problem can appear only once")
        return self


class AdminContest(ContestIn):
    state: str


class PlagiarismSide(BaseModel):
    submission_id: int
    username: str


class PlagiarismMatch(BaseModel):
    similarity: float
    a: PlagiarismSide
    b: PlagiarismSide
