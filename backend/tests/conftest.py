import os
import tempfile
import uuid

# Settings are read at import time, so set them before anything imports the app.
_TMP = tempfile.mkdtemp(prefix="judgebox-test-")
os.environ["DATABASE_URL"] = f"sqlite:///{_TMP}/test.db"
os.environ["QUEUE_MODE"] = "inline"
os.environ["RUNNER"] = "local"
os.environ["JUDGE_WORK_DIR"] = f"{_TMP}/work"
os.environ["SECRET_KEY"] = "test-secret-key-that-is-long-enough-for-hs256"
os.environ["ADMIN_USERNAMES"] = "admin_alice"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402


@pytest.fixture(scope="session")
def client():
    from app.main import app

    with TestClient(app) as test_client:  # runs startup: creates tables, seeds problems
        yield test_client


def make_user(client, username: str | None = None) -> dict:
    creds = {"username": username or f"user_{uuid.uuid4().hex[:8]}", "password": "correct-horse"}
    assert client.post("/api/auth/register", json=creds).status_code == 201
    token = client.post("/api/auth/login", json=creds).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def auth(client):
    return make_user(client)


@pytest.fixture(scope="session")
def admin(client):
    return make_user(client, "admin_alice")


def unique_slug(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:6]}"
