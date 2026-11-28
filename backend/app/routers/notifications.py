"""Notifications for likes and comments on a user's community recipes."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Notification, Recipe, User
from app.security import get_current_user


router = APIRouter(
    prefix="/notifications",
    tags=["notifications"],
)


def notification_dict(
    notification: Notification,
    db: Session,
) -> dict:

    actor = db.get(
        User,
        notification.actor_user_id,
    )

    recipe = db.get(
        Recipe,
        notification.recipe_id,
    )

    return {
        "id": notification.id,
        "type": notification.notification_type,

        "actor": {
            "id": (
                actor.id
                if actor
                else notification.actor_user_id
            ),
            "display_name": (
                actor.display_name
                if actor
                else "Unknown user"
            ),
        },

        "recipe": {
            "id": (
                recipe.id
                if recipe
                else notification.recipe_id
            ),
            "title": (
                recipe.title
                if recipe
                else "Deleted recipe"
            ),
        },

        "is_read": notification.is_read,
        "created_at": notification.created_at.isoformat(),
    }


@router.get("")
def list_notifications(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = (
        select(Notification)
        .where(
            Notification.recipient_user_id
            == user.id
        )
        .order_by(
            Notification.created_at.desc(),
            Notification.id.desc(),
        )
        .limit(50)
    )

    return [
        notification_dict(notification, db)
        for notification in db.scalars(query)
    ]


@router.patch("/read-all")
def mark_all_read(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = select(Notification).where(
        Notification.recipient_user_id == user.id,
        Notification.is_read.is_(False),
    )

    for notification in db.scalars(query):
        notification.is_read = True

    db.commit()

    return {"ok": True}


@router.patch("/{notification_id}/read")
def mark_read(
    notification_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    notification = db.scalar(
        select(Notification).where(
            Notification.id == notification_id,
            Notification.recipient_user_id == user.id,
        )
    )

    if notification is None:
        raise HTTPException(
            status_code=404,
            detail="Notification not found.",
        )

    notification.is_read = True
    db.commit()

    return {"ok": True}