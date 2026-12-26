"""JudgeBox API. Run locally with: uvicorn app.main:app --reload"""

import logging
import os
import threading
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from .config import settings
from .db import Base, SessionLocal, engine
from .memory import release_memory
from .routes import accounts, admin, contests, problems, submissions
from .seed import seed
from .worker import finish_work, unfinished_work

logging.basicConfig(level=logging.INFO, format="%(levelname)s:     %(name)s: %(message)s")
log = logging.getLogger(__name__)


def warm_up_sandbox() -> None:
    from .judge.runner import get_runner

    try:
        get_runner(settings.runner, settings.sandbox_image).warm_up(settings.work_dir)
    except Exception:
        log.exception("the WebAssembly sandbox could not warm up")


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        seed(db)
    release_memory()  # building the starter tests uses a lot of memory once; give it back
    os.makedirs(settings.work_dir, exist_ok=True)
    if settings.runner == "wasm":
        threading.Thread(target=warm_up_sandbox, daemon=True).start()
    if settings.queue_mode == "inline":
        # Found before the server takes requests, so new work is never picked up twice.
        submission_ids, run_ids = unfinished_work()
        if submission_ids or run_ids:
            threading.Thread(target=finish_work, args=(submission_ids, run_ids), daemon=True).start()
    yield


app = FastAPI(title="JudgeBox", version="1.0.0", lifespan=lifespan)

for module in (accounts, problems, submissions, contests, admin):
    app.include_router(module.router)


@app.get("/healthz")
def healthz():
    return {"ok": True}


# The web app. Mounted last so the /api routes above take priority.
app.mount("/", StaticFiles(directory=Path(__file__).parent / "static", html=True), name="static")
