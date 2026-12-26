"""The production path: the API puts the job on a Redis queue, a separate worker judges it.
fakeredis stands in for a real Redis server so this runs anywhere."""

import dataclasses

import fakeredis
from rq import Queue, SimpleWorker

from app import jobs


def test_queued_submission_is_judged_by_rq_worker(client, auth, monkeypatch):
    redis = fakeredis.FakeStrictRedis()
    queue = Queue(jobs.QUEUE_NAME, connection=redis)
    monkeypatch.setattr(jobs, "settings", dataclasses.replace(jobs.settings, queue_mode="rq"))
    monkeypatch.setattr(jobs, "get_queue", lambda: queue)

    created = client.post(
        "/api/submissions",
        json={"problem_slug": "a-plus-b", "language": "python", "source": "print(sum(map(int, input().split())))"},
        headers=auth,
    )
    assert created.status_code == 202
    submission_id = created.json()["id"]

    # Nothing has judged it yet: the API only queued it.
    assert client.get(f"/api/submissions/{submission_id}", headers=auth).json()["status"] == "queued"
    assert queue.count == 1

    SimpleWorker([queue], connection=redis).work(burst=True)  # process everything, then stop

    result = client.get(f"/api/submissions/{submission_id}", headers=auth).json()
    assert result["status"] == "done"
    assert result["verdict"] == "Accepted"


def test_judging_twice_is_harmless(client, auth):
    """RQ may retry a job after a worker crash; a finished submission must not change."""
    from app.worker import judge_submission

    created = client.post(
        "/api/submissions",
        json={"problem_slug": "a-plus-b", "language": "python", "source": "print(sum(map(int, input().split())))"},
        headers=auth,
    ).json()
    first = client.get(f"/api/submissions/{created['id']}", headers=auth).json()
    judge_submission(created["id"])
    second = client.get(f"/api/submissions/{created['id']}", headers=auth).json()
    assert first == second
