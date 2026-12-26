"""The Run button, C, decimal answers, rate limits, invite codes and plagiarism checks."""

import dataclasses

from app.plagiarism import fingerprints, similarity
from app.judge.verdicts import float_match
from tests.conftest import make_user
from tests.test_admin import add_test, new_problem, submit, verdict_of


def run(client, headers, source, language="python", stdin="", **extra):
    body = {"language": language, "source": source, "input": stdin} | extra
    created = client.post("/api/runs", json=body, headers=headers)
    assert created.status_code == 202, created.text
    return client.get(f"/api/runs/{created.json()['id']}", headers=headers).json()


# ---------- Run button ----------

def test_run_shows_output_for_custom_input(client, auth):
    result = run(client, auth, "a, b = map(int, input().split())\nprint(a * b)\n", stdin="6 7\n")
    assert result["status"] == "done"
    assert result["verdict"] == "OK"
    assert result["output"].strip() == "42"


def test_run_shows_compile_errors(client, auth):
    result = run(client, auth, "int main( {", language="cpp")
    assert result["verdict"] == "Compile Error"
    assert "error" in result["stderr"]


def test_run_uses_the_problem_time_limit(client, auth):
    result = run(client, auth, "while True:\n    pass\n", problem_slug="a-plus-b")
    assert result["verdict"] == "Time Limit Exceeded"


def test_runs_are_private(client, auth):
    created = client.post("/api/runs", json={"language": "python", "source": "print(1)"}, headers=auth)
    stranger = make_user(client)
    assert client.get(f"/api/runs/{created.json()['id']}", headers=stranger).status_code == 404


def test_runs_do_not_appear_in_submission_history(client):
    headers = make_user(client)
    run(client, headers, "print(1)")
    assert client.get("/api/submissions", headers=headers).json() == []


# ---------- C language ----------

def test_c_solution_is_accepted(client, auth):
    source = '#include <stdio.h>\nint main(void){long long a,b;scanf("%lld %lld",&a,&b);printf("%lld\\n",a+b);return 0;}\n'
    assert verdict_of(client, auth, submit(client, auth, "a-plus-b", source, language="c")) == "Accepted"


def test_c_is_listed_in_config(client):
    assert client.get("/api/config").json()["languages"] == ["cpp", "c", "python"]


# ---------- decimal answers ----------

def test_float_checker_allows_tiny_differences():
    assert float_match("0.3333333", "0.333333333")
    assert float_match("1e9", "1000000000.0000001")
    assert not float_match("0.334", "0.333")
    assert not float_match("1 2", "1")
    assert not float_match("nan", "1.0")
    assert not float_match("abc", "abd")


def test_problem_with_float_checker(client, admin, auth):
    slug = new_problem(client, admin, checker="float", statement="Print 1/n.")
    add_test(client, admin, slug, "3\n", "0.333333333333\n")
    assert verdict_of(client, auth, submit(client, auth, slug, "print(f'{1/int(input()):.7f}')")) == "Accepted"
    assert verdict_of(client, auth, submit(client, auth, slug, "print('0.33')")) == "Wrong Answer"


# ---------- rate limit ----------

def test_too_many_submissions_get_429(client, monkeypatch):
    from app.routes import submissions

    monkeypatch.setattr(submissions, "settings", dataclasses.replace(submissions.settings, submit_rate_per_minute=3))
    headers = make_user(client)
    for _ in range(2):
        assert submit(client, headers, "a-plus-b", "print(3)").status_code == 202
    assert client.post("/api/runs", json={"language": "python", "source": "print(1)"}, headers=headers).status_code == 202
    blocked = submit(client, headers, "a-plus-b", "print(3)")
    assert blocked.status_code == 429
    assert "at most 3" in blocked.json()["detail"]


# ---------- invite code ----------

def test_invite_code_is_required_when_set(client, monkeypatch):
    from app.routes import accounts

    monkeypatch.setattr(accounts, "settings", dataclasses.replace(accounts.settings, signup_code="club2027"))
    assert client.get("/api/config").json()["signup_code_required"] is True
    creds = {"username": "invited_one", "password": "password123"}
    assert client.post("/api/auth/register", json=creds).status_code == 403
    assert client.post("/api/auth/register", json=creds | {"invite_code": "wrong"}).status_code == 403
    assert client.post("/api/auth/register", json=creds | {"invite_code": "club2027"}).status_code == 201


def test_login_with_an_email_gives_a_clean_401(client):
    response = client.post("/api/auth/login", json={"username": "someone@gmail.com", "password": "password123"})
    assert response.status_code == 401


# ---------- plagiarism ----------

ORIGINAL = """
#include <bits/stdc++.h>
using namespace std;
int main() {
    int n; cin >> n;
    vector<long long> a(n);
    for (int i = 0; i < n; i++) cin >> a[i];
    long long best = a[0], cur = 0;
    for (int i = 0; i < n; i++) { cur = max(a[i], cur + a[i]); best = max(best, cur); }
    cout << best << endl;
}
"""
RENAMED = """
#include <bits/stdc++.h>
using namespace std;
// totally my own work
int main() {
    int count; cin >> count;
    vector<long long> nums(count);
    for (int k = 0; k < count; k++) cin >> nums[k];
    long long answer = nums[0], running = 0;
    for (int k = 0; k < count; k++) { running = max(nums[k], running + nums[k]); answer = max(answer, running); }
    cout << answer << endl;
}
"""
DIFFERENT = """
n = int(input())
xs = list(map(int, input().split()))
prefix, low, best = 0, 0, xs[0]
for x in xs:
    prefix += x
    best = max(best, prefix - low)
    low = min(low, prefix)
print(best)
"""


def test_renamed_copy_is_detected():
    assert similarity(fingerprints(ORIGINAL, "cpp"), fingerprints(RENAMED, "cpp")) > 0.9


def test_different_solution_scores_low():
    assert similarity(fingerprints(ORIGINAL, "cpp"), fingerprints(DIFFERENT, "python")) < 0.2


def test_plagiarism_report_flags_copied_solutions(client, admin):
    slug = new_problem(client, admin)
    add_test(client, admin, slug, "1\n5\n", "5\n")
    original_author, copier, honest = make_user(client), make_user(client), make_user(client)
    submit(client, original_author, slug, ORIGINAL, language="cpp")
    submit(client, copier, slug, RENAMED, language="cpp")
    submit(client, honest, slug, DIFFERENT)

    matches = client.get(f"/api/admin/plagiarism?problem={slug}", headers=admin).json()
    assert len(matches) == 1
    assert matches[0]["similarity"] > 0.9


def test_test_cache_notices_added_tests(client, admin, monkeypatch):
    from app import worker
    from app.db import SessionLocal
    from app.models import Problem

    monkeypatch.setattr(worker, "CACHE_TESTS", True)
    slug = new_problem(client, admin)
    add_test(client, admin, slug, "1\n", "2\n")
    with SessionLocal() as db:
        problem = db.query(Problem).filter_by(slug=slug).one()
        first = worker.load_tests(db, problem)
        assert worker.load_tests(db, problem) is first  # served from memory
    add_test(client, admin, slug, "2\n", "4\n")
    with SessionLocal() as db:
        problem = db.query(Problem).filter_by(slug=slug).one()
        assert [i for i, _ in worker.load_tests(db, problem)] == ["1\n", "2\n"]


def test_hosted_database_urls_are_accepted(monkeypatch):
    from app.config import _database_url

    neon = "postgresql://maryam:secret@ep-cool-1234.ap-southeast-1.aws.neon.tech/neondb?sslmode=require"
    monkeypatch.setenv("DATABASE_URL", neon)
    assert _database_url() == neon.replace("postgresql://", "postgresql+psycopg://", 1)
    monkeypatch.setenv("DATABASE_URL", "postgres://u:p@host/db")
    assert _database_url() == "postgresql+psycopg://u:p@host/db"
    monkeypatch.setenv("DATABASE_URL", "sqlite:///./x.db")
    assert _database_url() == "sqlite:///./x.db"


def test_config_reports_the_sandbox(client):
    assert client.get("/api/config").json()["sandbox"] == "local"


def test_work_left_by_a_restart_is_finished(client, auth):
    from app import worker
    from app.db import SessionLocal
    from app.models import Problem, Submission, User

    with SessionLocal() as db:
        problem = db.query(Problem).filter_by(slug="a-plus-b").one()
        user = db.query(User).first()
        stuck = Submission(user_id=user.id, problem_id=problem.id, language="python",
                           source="a, b = map(int, input().split())\nprint(a + b)\n", status="running")
        db.add(stuck)
        db.commit()
        stuck_id = stuck.id
    submissions, runs = worker.unfinished_work()
    assert stuck_id in submissions
    worker.finish_work(submissions, runs)
    with SessionLocal() as db:
        done = db.get(Submission, stuck_id)
        assert (done.status, done.verdict) == ("done", "Accepted")
