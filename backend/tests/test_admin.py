"""Admins create problems and tests from the browser, fix tests and rejudge."""

from tests.conftest import unique_slug

DOUBLE = "print(2 * int(input()))\n"


def new_problem(client, admin, **overrides) -> str:
    body = {
        "slug": unique_slug("double"),
        "title": "Double it",
        "statement": "Print 2n.",
        "time_limit_ms": 1000,
        "memory_limit_mb": 256,
        "checker": "exact",
        "is_public": True,
    } | overrides
    response = client.post("/api/admin/problems", json=body, headers=admin)
    assert response.status_code == 201, response.text
    return body["slug"]


def add_test(client, admin, slug, test_input, output, sample=False):
    body = {"input": test_input, "expected_output": output, "is_sample": sample}
    response = client.post(f"/api/admin/problems/{slug}/tests", json=body, headers=admin)
    assert response.status_code == 201, response.text
    return response.json()["id"]


def submit(client, headers, slug, source, language="python", **extra):
    body = {"problem_slug": slug, "language": language, "source": source} | extra
    return client.post("/api/submissions", json=body, headers=headers)


def verdict_of(client, headers, response):
    return client.get(f"/api/submissions/{response.json()['id']}", headers=headers).json()["verdict"]


def test_admin_pages_need_login_and_admin(client, auth):
    assert client.get("/api/admin/problems").status_code == 401
    assert client.get("/api/admin/problems", headers=auth).status_code == 403


def test_me_reports_admin_status(client, auth, admin):
    assert client.get("/api/me", headers=admin).json() == {"username": "admin_alice", "is_admin": True}
    assert client.get("/api/me", headers=auth).json()["is_admin"] is False


def test_created_problem_can_be_solved(client, admin, auth):
    slug = new_problem(client, admin)
    add_test(client, admin, slug, "3\n", "6\n", sample=True)
    add_test(client, admin, slug, "1000000\n", "2000000\n")

    detail = client.get(f"/api/problems/{slug}").json()
    assert detail["title"] == "Double it"
    assert len(detail["samples"]) == 1
    assert slug in [p["slug"] for p in client.get("/api/problems").json()]

    assert verdict_of(client, auth, submit(client, auth, slug, DOUBLE)) == "Accepted"
    assert verdict_of(client, auth, submit(client, auth, slug, "print(int(input()) + 3)")) == "Wrong Answer"


def test_solved_problems_are_marked(client, admin, auth):
    slug = new_problem(client, admin)
    add_test(client, admin, slug, "4\n", "8\n")
    submit(client, auth, slug, DOUBLE)
    listing = {p["slug"]: p["solved"] for p in client.get("/api/problems", headers=auth).json()}
    assert listing[slug] is True
    assert listing["a-plus-b"] is False


def test_duplicate_and_invalid_slugs_are_rejected(client, admin):
    slug = new_problem(client, admin)
    body = {"slug": slug, "title": "x", "statement": "x"}
    assert client.post("/api/admin/problems", json=body, headers=admin).status_code == 409
    body["slug"] = "Bad Slug!"
    assert client.post("/api/admin/problems", json=body, headers=admin).status_code == 422


def test_problem_can_be_edited(client, admin):
    slug = new_problem(client, admin)
    body = {"title": "Double it, fast", "statement": "Print 2n.", "time_limit_ms": 500, "memory_limit_mb": 64}
    updated = client.put(f"/api/admin/problems/{slug}", json=body, headers=admin).json()
    assert updated["title"] == "Double it, fast"
    assert updated["time_limit_ms"] == 500


def test_tests_can_be_listed_and_deleted(client, admin):
    slug = new_problem(client, admin)
    first = add_test(client, admin, slug, "1\n", "2\n")
    add_test(client, admin, slug, "2\n", "4\n")
    assert len(client.get(f"/api/admin/problems/{slug}/tests", headers=admin).json()) == 2
    assert client.delete(f"/api/admin/tests/{first}", headers=admin).status_code == 204
    remaining = client.get(f"/api/admin/problems/{slug}/tests", headers=admin).json()
    assert [t["input"] for t in remaining] == ["2\n"]


def test_fixing_a_test_and_rejudging_changes_the_verdict(client, admin, auth):
    slug = new_problem(client, admin)
    bad = add_test(client, admin, slug, "2\n", "5\n")  # oops: 2 doubled is 4
    response = submit(client, auth, slug, DOUBLE)
    assert verdict_of(client, auth, response) == "Wrong Answer"

    client.delete(f"/api/admin/tests/{bad}", headers=admin)
    add_test(client, admin, slug, "2\n", "4\n")
    assert client.post(f"/api/admin/problems/{slug}/rejudge", headers=admin).json() == {"queued": 1}
    assert verdict_of(client, auth, response) == "Accepted"


def test_hidden_problem_is_invisible_to_students(client, admin, auth):
    slug = new_problem(client, admin, is_public=False)
    assert client.get(f"/api/problems/{slug}", headers=auth).status_code == 404
    assert slug not in [p["slug"] for p in client.get("/api/problems").json()]
    assert submit(client, auth, slug, DOUBLE).status_code == 404
    assert client.get(f"/api/problems/{slug}", headers=admin).status_code == 200


def test_admin_can_read_anyones_code(client, admin, auth):
    response = submit(client, auth, "a-plus-b", "print(sum(map(int, input().split())))")
    detail = client.get(f"/api/admin/submissions/{response.json()['id']}", headers=admin).json()
    assert "sum(map(int" in detail["source"]


def test_stats(client, admin):
    stats = client.get("/api/admin/stats", headers=admin).json()
    assert stats["problems"] >= 6 and stats["users"] >= 1
