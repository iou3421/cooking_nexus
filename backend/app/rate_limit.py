"""Database-backed login rate limiting."""

import hashlib
import hmac
import time

from fastapi import HTTPException, Request
from sqlalchemy import delete, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import config
from app.models import LoginRateLimit

def make_key(scope: str, value: str) -> str:
    """Avoid storing raw email addresses or IP addresses."""

    return hmac.new(
        config.JWT_SECRET.encode("utf-8"),
        f"login-rate:{scope}:{value}".encode("utf-8"),
        hashlib.sha256
    ).hexdigest()

def client_ip(request: Request) -> str:
    """Use the client address supplied by the ASGI server."""

    if request.client is None:
        return "unknown"

    return request.client.host

def reserve_attempt(
    db: Session,
    key: str,
    window_start: int,
    expires_at: int,
    limit: int
) -> bool:
    """Atomically reserve one login attempt."""

    try:
        with db.begin_nested():
            db.add(
                LoginRateLimit(
                    key=key,
                    window_start=window_start,
                    attempts=0,
                    expires_at=expires_at
                )
            )

            db.flush()

    except IntegrityError:
        # Another request already created this counter.
        pass

    result = db.execute(
        update(LoginRateLimit)
        .where(
            LoginRateLimit.key == key,
            LoginRateLimit.window_start == window_start,
            LoginRateLimit.attempts < limit
        )
        .values(
            attempts=LoginRateLimit.attempts + 1
        )
    )

    return result.rowcount == 1

def check_login_rate_limit(
    db: Session,
    request: Request,
    email: str
) -> None:
    """Reserve login attempts before password verification."""

    now = int(time.time())

    window = config.LOGIN_RATE_WINDOW_SECONDS

    window_start = now - (now % window)

    expires_at = window_start + window

    retry_after = max(1, expires_at - now)

    # Remove expired rate-limit records.
    db.execute(
        delete(LoginRateLimit).where(
            LoginRateLimit.expires_at <= now
        )
    )

    buckets = [
        (
            make_key("ip", client_ip(request)),
            config.LOGIN_RATE_IP_LIMIT
        ),
        (
            make_key("email", email.strip().lower()),
            config.LOGIN_RATE_EMAIL_LIMIT
        )
    ]

    for key, limit in buckets:
        allowed = reserve_attempt(
            db,
            key,
            window_start,
            expires_at,
            limit
        )

        if not allowed:
            db.rollback()

            raise HTTPException(
                status_code=429,
                detail=(
                    "Too many login attempts. "
                    f"Please try again in {retry_after} seconds."
                ),
                headers={
                    "Retry-After": str(retry_after)
                }
            )

    db.commit()