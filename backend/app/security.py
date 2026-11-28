"""Password hashing, session tokens, and the "who is logged in" dependency."""
from datetime import datetime, timedelta, timezone

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError
from fastapi import Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session

from app import config
from app.database import get_db
from app.models import User

hasher = PasswordHasher()
# Used so a login with an unknown email takes as long as one with a real email.
DUMMY_HASH = hasher.hash("not-a-real-password")


def hash_password(password: str) -> str:
    return hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return hasher.verify(password_hash, password)
    except (VerifyMismatchError, InvalidHashError):
        return False


def create_token(user: User) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user.id),
        "ver": user.token_version,
        "iat": now,
        "exp": now + timedelta(minutes=config.SESSION_MINUTES),
    }
    return jwt.encode(payload, config.JWT_SECRET, algorithm=config.JWT_ALGORITHM)


def set_session_cookie(response: Response, user: User) -> None:
    response.set_cookie(
        key=config.COOKIE_NAME,
        value=create_token(user),
        max_age=config.SESSION_MINUTES * 60,
        httponly=True,       # JavaScript can't read it
        samesite="lax",
        secure=config.COOKIE_SECURE,
        path="/",
    )


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(config.COOKIE_NAME, path="/", httponly=True, samesite="lax", secure=config.COOKIE_SECURE)


def user_from_request(request: Request, db: Session) -> User | None:
    token = request.cookies.get(config.COOKIE_NAME)
    if not token:
        return None
    try:
        payload = jwt.decode(
    token,
    config.JWT_SECRET,
    algorithms=[config.JWT_ALGORITHM],
    options={
        "require": [
            "sub",
            "ver",
            "iat",
            "exp"
        ]
    }
)
        user = db.get(User, int(payload["sub"]))
    except (jwt.PyJWTError, KeyError, ValueError):
        return None
    if user is None or payload.get("ver") != user.token_version:
        return None
    return user


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    """Use in any route that needs a logged-in user. Returns 401 otherwise."""
    user = user_from_request(request, db)
    if user is None:
        raise HTTPException(status_code=401, detail="Please sign in to continue.")
    return user
