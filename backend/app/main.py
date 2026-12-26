"""JudgeBox API. Run locally with: uvicorn app.main:app --reload"""

import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from .config import settings
from .db import Base, SessionLocal, engine
from .routes import accounts, admin, contests, problems, submissions
from .seed import seed


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        seed(db)
    os.makedirs(settings.work_dir, exist_ok=True)
    yield


app = FastAPI(title="JudgeBox", version="1.0.0", lifespan=lifespan)

for module in (accounts, problems, submissions, contests, admin):
    app.include_router(module.router)


@app.get("/healthz")
def healthz():
    return {"ok": True}


# The web app. Mounted last so the /api routes above take priority.
app.mount("/", StaticFiles(directory=Path(__file__).parent / "static", html=True), name="static")
