import hmac

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..auth import create_token, current_user, hash_password, is_admin, verify_password
from ..config import settings
from ..db import get_db
from ..judge.harness import LANGUAGES
from ..models import User
from ..schemas import Login, Me, PublicConfig, Registration, Token

router = APIRouter(prefix="/api", tags=["accounts"])


@router.get("/config", response_model=PublicConfig)
def public_config():
    """What the sign-up page needs to know before anyone logs in."""
    return PublicConfig(
        signup_code_required=bool(settings.signup_code),
        languages=list(LANGUAGES),
        submit_rate_per_minute=settings.submit_rate_per_minute,
        sandbox=settings.runner,
        memory_cap_mb=settings.wasm_max_memory_mb if settings.runner == "wasm" else 0,
    )


@router.post("/auth/register", status_code=status.HTTP_201_CREATED)
def register(body: Registration, db: Session = Depends(get_db)):
    if settings.signup_code and not hmac.compare_digest(body.invite_code.encode(), settings.signup_code.encode()):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "That invite code is wrong")
    db.add(User(username=body.username, password_hash=hash_password(body.password)))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "That username is taken")
    return {"username": body.username}


@router.post("/auth/login", response_model=Token)
def login(body: Login, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.username == body.username))
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Wrong username or password")
    return Token(access_token=create_token(user.id))


@router.get("/me", response_model=Me)
def me(user: User = Depends(current_user)):
    return Me(username=user.username, is_admin=is_admin(user))
