"""The full request flow: accounts, problems, submit, verdict, privacy."""

from tests.conftest import make_user

PY_SUM_OK = "a, b = map(int, input().split())\nprint(a + b)\n"
CPP_SUM_INT = '#include <iostream>\nint main(){int a,b;std::cin>>a>>b;std::cout<<a+b<<"\\n";}\n'


def submit(client, auth, source, language="python", slug="a-plus-b"):
    return client.post(
        "/api/submissions",
        json={"problem_slug": slug, "language": language, "source": source},
        headers=auth,
    )


def test_health(client):
    assert client.get("/healthz").json() == {"ok": True}


def test_web_page_is_served(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "JudgeBox" in response.text


def test_starter_problems_are_listed(client):
    slugs = [p["slug"] for p in client.get("/api/problems").json()]
    assert slugs[:6] == ["a-plus-b", "reverse-words", "max-subarray", "count-primes", "balanced-brackets", "grid-path"]


def test_problem_shows_only_sample_tests(client):
    problem = client.get("/api/problems/a-plus-b").json()
    assert problem["title"] == "A + B"
    assert len(problem["samples"]) == 2  # the 4 hidden tests stay hidden


def test_unknown_problem_is_404(client):
    assert client.get("/api/problems/nope").status_code == 404


def test_duplicate_username_is_409(client):
    creds = {"username": "same_name", "password": "password123"}
    assert client.post("/api/auth/register", json=creds).status_code == 201
    assert client.post("/api/auth/register", json=creds).status_code == 409


def test_wrong_password_is_401(client):
    creds = {"username": "pw_check", "password": "password123"}
    client.post("/api/auth/register", json=creds)
    bad = client.post("/api/auth/login", json={"username": "pw_check", "password": "wrong-password"})
    assert bad.status_code == 401


def test_short_password_is_rejected(client):
    assert client.post("/api/auth/register", json={"username": "shorty", "password": "123"}).status_code == 422


def test_submitting_requires_login(client):
    assert submit(client, {}, PY_SUM_OK).status_code == 401


def test_bad_token_is_401(client):
    assert submit(client, {"Authorization": "Bearer not-a-real-token"}, PY_SUM_OK).status_code == 401


def test_submit_returns_202_then_accepted(client, auth):
    created = submit(client, auth, PY_SUM_OK)
    assert created.status_code == 202
    submission_id = created.json()["id"]

    result = client.get(f"/api/submissions/{submission_id}", headers=auth).json()
    assert result["status"] == "done"
    assert result["verdict"] == "Accepted"
    assert result["time_ms"] is not None


def test_wrong_answer_reports_failing_test_number(client, auth):
    submission_id = submit(client, auth, CPP_SUM_INT, language="cpp").json()["id"]
    result = client.get(f"/api/submissions/{submission_id}", headers=auth).json()
    assert result["verdict"] == "Wrong Answer"
    assert result["failed_test"] == 5  # 2·10^9 + 2·10^9 overflows a 32-bit int


def test_compile_error_shows_compiler_message(client, auth):
    submission_id = submit(client, auth, "int main( {", language="cpp").json()["id"]
    result = client.get(f"/api/submissions/{submission_id}", headers=auth).json()
    assert result["verdict"] == "Compile Error"
    assert "error" in result["message"]


def test_other_users_cannot_see_my_submission(client, auth):
    submission_id = submit(client, auth, PY_SUM_OK).json()["id"]
    stranger = make_user(client)
    assert client.get(f"/api/submissions/{submission_id}", headers=stranger).status_code == 404


def test_unknown_language_is_422(client, auth):
    assert submit(client, auth, PY_SUM_OK, language="java").status_code == 422


def test_huge_source_is_413(client, auth):
    assert submit(client, auth, "#" * (65 * 1024)).status_code == 413


def test_history_is_filtered_by_problem(client):
    auth = make_user(client)
    submit(client, auth, PY_SUM_OK)
    submit(client, auth, "print(input())", slug="reverse-words")
    rows = client.get("/api/submissions?problem=a-plus-b", headers=auth).json()
    assert [r["problem_slug"] for r in rows] == ["a-plus-b"]
