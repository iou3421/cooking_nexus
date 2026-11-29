"""Register, login, logout, and the current user's profile."""
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.rate_limit import check_login_rate_limit
from app.database import get_db
from app.models import User
from app.schemas import LoginIn, MeUpdate, RegisterIn, UserOut
from app.security import (DUMMY_HASH, clear_session_cookie, get_current_user, hash_password,
                          set_session_cookie, user_from_request, verify_password)

router = APIRouter(tags=["auth"])


@router.post("/auth/register", response_model=UserOut, status_code=201)
def register(data: RegisterIn, db: Session = Depends(get_db)):
    email = data.email.lower()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(status_code=409, detail="An account with that email already exists.")
    user = User(email=email, password_hash=hash_password(data.password),
                display_name=data.display_name, dietary_preferences=[])
    db.add(user)
    db.commit()
    db.refresh(user)
    return user




@router.post("/auth/login", response_model=UserOut)
def login(
    data: LoginIn,
    request: Request,
    response: Response,
    db: Session = Depends(get_db)
):
    email = data.email.lower()

    check_login_rate_limit(
        db,
        request,
        email
    )

    user = db.scalar(
        select(User).where(
            User.email == email
        )
    )

    if user is None:
        verify_password(
            data.password,
            DUMMY_HASH
        )

        raise HTTPException(
            status_code=401,
            detail="Invalid email or password."
        )

    if not verify_password(
        data.password,
        user.password_hash
    ):
        raise HTTPException(
            status_code=401,
            detail="Invalid email or password."
        )

    set_session_cookie(response, user)

    return user

@router.post("/auth/logout", status_code=204)
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    user = user_from_request(request, db)
    if user is not None:
        user.token_version += 1  # invalidates every existing cookie for this user
        db.commit()
    clear_session_cookie(response)
    response.status_code = 204
    return response


@router.get("/me", response_model=UserOut)
def get_me(user: User = Depends(get_current_user)):
    return user


@router.patch("/me", response_model=UserOut)
def update_me(data: MeUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    changes = data.model_dump(exclude_unset=True)
    if "display_name" in changes:
        user.display_name = changes["display_name"]
    if "dietary_preferences" in changes:
        user.dietary_preferences = [t.strip() for t in changes["dietary_preferences"] if t.strip()]
    db.commit()
    db.refresh(user)
    return user
