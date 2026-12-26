"""Contest visibility, which submissions count, and the leaderboard maths."""

from datetime import datetime, timedelta, timezone

from app.contests import Attempt, compute_leaderboard
from tests.conftest import make_user, unique_slug
from tests.test_admin import DOUBLE, add_test, new_problem, submit

START = datetime(2027, 3, 1, 10, 0, tzinfo=timezone.utc)


def at(minutes: int) -> datetime:
    return START + timedelta(minutes=minutes)


def iso(dt: datetime) -> str:
    return dt.isoformat()


def contest_body(slug, problem_slug, starts, ends):
    return {
        "slug": slug,
        "title": "Weekly contest",
        "description": "Good luck!",
        "starts_at": iso(starts),
        "ends_at": iso(ends),
        "problems": [{"label": "A", "problem_slug": problem_slug}],
    }


# ---------- leaderboard maths ----------

def test_more_solved_beats_lower_penalty():
    board = compute_leaderboard(START, ["A", "B"], [
        Attempt("asha", "A", "Accepted", at(5)),
        Attempt("asha", "B", "Accepted", at(100)),
        Attempt("ravi", "A", "Accepted", at(1)),
    ])
    assert [(r.username, r.solved, r.rank) for r in board] == [("asha", 2, 1), ("ravi", 1, 2)]


def test_penalty_is_minutes_plus_20_per_wrong_try():
    board = compute_leaderboard(START, ["A"], [
        Attempt("asha", "A", "Wrong Answer", at(3)),
        Attempt("asha", "A", "Time Limit Exceeded", at(8)),
        Attempt("asha", "A", "Accepted", at(12)),
    ])
    assert board[0].penalty == 12 + 2 * 20
    assert board[0].cells["A"].tries == 2


def test_compile_errors_cost_nothing_and_later_submissions_are_ignored():
    board = compute_leaderboard(START, ["A"], [
        Attempt("asha", "A", "Compile Error", at(1)),
        Attempt("asha", "A", "Accepted", at(4)),
        Attempt("asha", "A", "Wrong Answer", at(9)),  # after solving: no effect
    ])
    assert board[0].penalty == 4
    assert board[0].cells["A"].tries == 0


def test_wrong_tries_on_an_unsolved_problem_add_no_penalty():
    board = compute_leaderboard(START, ["A", "B"], [
        Attempt("asha", "A", "Accepted", at(10)),
        Attempt("asha", "B", "Wrong Answer", at(20)),
    ])
    assert board[0].penalty == 10
    assert board[0].cells["B"].solved is False and board[0].cells["B"].tries == 1


def test_lower_penalty_wins_and_exact_ties_share_a_rank():
    board = compute_leaderboard(START, ["A"], [
        Attempt("cara", "A", "Accepted", at(30)),
        Attempt("asha", "A", "Accepted", at(10)),
        Attempt("ravi", "A", "Accepted", at(10)),
    ])
    assert [(r.username, r.rank) for r in board] == [("asha", 1), ("ravi", 1), ("cara", 3)]


def test_pending_submissions_are_not_counted():
    assert compute_leaderboard(START, ["A"], [Attempt("asha", "A", None, at(1))]) == []


# ---------- contests through the API ----------

def test_problems_stay_secret_until_the_contest_starts(client, admin, auth):
    problem = new_problem(client, admin, is_public=False)
    add_test(client, admin, problem, "2\n", "4\n")
    slug = unique_slug("weekly")
    now = datetime.now(timezone.utc)
    body = contest_body(slug, problem, now + timedelta(hours=1), now + timedelta(hours=3))
    assert client.post("/api/admin/contests", json=body, headers=admin).status_code == 201

    detail = client.get(f"/api/contests/{slug}", headers=auth).json()
    assert detail["state"] == "upcoming"
    assert detail["problems"] == []
    assert client.get(f"/api/problems/{problem}", headers=auth).status_code == 404
    assert client.get(f"/api/contests/{slug}", headers=admin).json()["problems"][0]["label"] == "A"


def test_running_contest_counts_submissions_on_the_leaderboard(client, admin):
    problem = new_problem(client, admin, is_public=False)
    add_test(client, admin, problem, "2\n", "4\n")
    slug = unique_slug("live")
    now = datetime.now(timezone.utc)
    body = contest_body(slug, problem, now - timedelta(minutes=30), now + timedelta(hours=1))
    client.post("/api/admin/contests", json=body, headers=admin)

    asha, ravi = make_user(client, unique_slug("asha").replace("-", "_")), make_user(client)
    assert client.get(f"/api/contests/{slug}", headers=asha).json()["state"] == "running"
    submit(client, asha, problem, "print(5)", contest_slug=slug)  # wrong
    created = submit(client, asha, problem, DOUBLE, contest_slug=slug)
    assert created.json()["contest_slug"] == slug
    submit(client, ravi, problem, "print(5)", contest_slug=slug)

    board = client.get(f"/api/contests/{slug}/leaderboard").json()
    assert board["labels"] == ["A"]
    leader, second = board["rows"]
    assert leader["solved"] == 1 and leader["cells"]["A"]["tries"] == 1
    assert leader["penalty"] == leader["cells"]["A"]["minute"] + 20
    assert 29 <= leader["cells"]["A"]["minute"] <= 31
    assert second["solved"] == 0 and second["rank"] == 2


def test_after_the_contest_submissions_are_practice(client, admin, auth):
    problem = new_problem(client, admin, is_public=False)
    add_test(client, admin, problem, "2\n", "4\n")
    slug = unique_slug("past")
    now = datetime.now(timezone.utc)
    body = contest_body(slug, problem, now - timedelta(hours=3), now - timedelta(hours=1))
    client.post("/api/admin/contests", json=body, headers=admin)

    created = submit(client, auth, problem, DOUBLE, contest_slug=slug)
    assert created.status_code == 202
    assert created.json()["contest_slug"] is None
    assert client.get(f"/api/contests/{slug}/leaderboard").json()["rows"] == []


def test_submitting_a_problem_that_is_not_in_the_contest_fails(client, admin, auth):
    problem = new_problem(client, admin)
    slug = unique_slug("other")
    now = datetime.now(timezone.utc)
    client.post("/api/admin/contests", json=contest_body(slug, problem, now - timedelta(minutes=5), now + timedelta(hours=1)), headers=admin)
    response = submit(client, auth, "a-plus-b", "print(1)", contest_slug=slug)
    assert response.status_code == 400


def test_contest_can_be_edited(client, admin):
    first, second = new_problem(client, admin), new_problem(client, admin)
    slug = unique_slug("edit")
    now = datetime.now(timezone.utc)
    body = contest_body(slug, first, now + timedelta(days=1), now + timedelta(days=1, hours=2))
    client.post("/api/admin/contests", json=body, headers=admin)
    body["problems"] = [{"label": "A", "problem_slug": second}, {"label": "B", "problem_slug": first}]
    body["title"] = "Renamed"
    updated = client.put(f"/api/admin/contests/{slug}", json=body, headers=admin).json()
    assert updated["title"] == "Renamed"
    assert [p["problem_slug"] for p in updated["problems"]] == [second, first]


def test_bad_contests_are_rejected(client, admin):
    problem = new_problem(client, admin)
    now = datetime.now(timezone.utc)
    backwards = contest_body(unique_slug("bad"), problem, now, now - timedelta(hours=1))
    assert client.post("/api/admin/contests", json=backwards, headers=admin).status_code == 422

    no_zone = contest_body(unique_slug("bad"), problem, now, now + timedelta(hours=1))
    no_zone["starts_at"] = "2027-03-01T10:00:00"
    assert client.post("/api/admin/contests", json=no_zone, headers=admin).status_code == 422

    unknown = contest_body(unique_slug("bad"), "no-such-problem", now, now + timedelta(hours=1))
    assert client.post("/api/admin/contests", json=unknown, headers=admin).status_code == 400

    repeated = contest_body(unique_slug("bad"), problem, now, now + timedelta(hours=1))
    repeated["problems"].append({"label": "A", "problem_slug": "a-plus-b"})
    assert client.post("/api/admin/contests", json=repeated, headers=admin).status_code == 422


def test_contest_list_shows_state(client, admin):
    slug = unique_slug("listed")
    now = datetime.now(timezone.utc)
    client.post("/api/admin/contests", json=contest_body(slug, "a-plus-b", now - timedelta(minutes=1), now + timedelta(hours=1)), headers=admin)
    states = {c["slug"]: c["state"] for c in client.get("/api/contests").json()}
    assert states[slug] == "running"
