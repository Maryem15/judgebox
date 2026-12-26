"""All settings come from environment variables, so the same code runs locally and in Docker."""

import os
from dataclasses import dataclass


def _csv(name: str) -> frozenset[str]:
    return frozenset(part.strip() for part in os.getenv(name, "").split(",") if part.strip())


def _database_url() -> str:
    """Accept connection strings as hosts give them (Neon, Render: postgresql://...)."""
    url = os.getenv("DATABASE_URL", "sqlite:///./judgebox.db")
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix):]
    return url


@dataclass(frozen=True)
class Settings:
    database_url: str = _database_url()
    redis_url: str = os.getenv("REDIS_URL", "redis://localhost:6379/0")
    # "rq": submissions go to a Redis queue and a separate worker judges them (production).
    # "inline": the API judges them in a background task (quick local runs and tests).
    queue_mode: str = os.getenv("QUEUE_MODE", "inline")
    # "docker": every run in a locked-down container (production on your own server).
    # "wasm": every run in a WebAssembly sandbox (hosts without Docker, e.g. free plans).
    # "local": plain child process (tests and development only).
    runner: str = os.getenv("RUNNER", "local")
    sandbox_image: str = os.getenv("SANDBOX_IMAGE", "judgebox-sandbox:latest")
    # WebAssembly sandbox: Zig compiler (empty = the one from the ziglang package),
    # CPython for WebAssembly, a writable cache folder, and the largest memory limit allowed.
    wasm_zig: str = os.getenv("WASM_ZIG", "")
    wasm_python_home: str = os.getenv("WASM_PYTHON_HOME", "/opt/judgebox-wasm/cpython")
    wasm_cache_dir: str = os.getenv("WASM_CACHE_DIR", "/tmp/judgebox-wasm")
    wasm_max_memory_mb: int = int(os.getenv("WASM_MAX_MEMORY_MB", "256"))
    work_dir: str = os.getenv("JUDGE_WORK_DIR", "/tmp/judgebox")
    secret_key: str = os.getenv("SECRET_KEY", "dev-only-secret-change-me-before-going-live!")
    token_minutes: int = int(os.getenv("TOKEN_MINUTES", "1440"))

    # Usernames that get the admin pages, e.g. ADMIN_USERNAMES=maryam,clubhead
    admin_usernames: frozenset[str] = _csv("ADMIN_USERNAMES")
    # If set, people need this code to sign up (keeps a public server to your class or club).
    signup_code: str = os.getenv("SIGNUP_CODE", "")
    # Create the always-open "Practice Arena" contest on first start (set to 0 to skip).
    seed_practice_contest: bool = os.getenv("SEED_PRACTICE_CONTEST", "1") != "0"
    # Submissions plus runs allowed per user per minute.
    submit_rate_per_minute: int = int(os.getenv("SUBMIT_RATE_PER_MINUTE", "10"))

    max_source_bytes: int = 64 * 1024
    max_test_bytes: int = 16 * 1024 * 1024
    run_time_limit_ms: int = 2000  # limits for the Run button when no problem is open
    run_memory_limit_mb: int = 256


settings = Settings()
