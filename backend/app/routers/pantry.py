"""Pantry items. Every query is filtered by the logged-in user."""
from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import PantryItem, User
from app.schemas import PantryIn, PantryOut, PantryUpdate
from app.security import get_current_user

router = APIRouter(prefix="/pantry", tags=["pantry"])


def get_owned_item(db: Session, item_id: int, user: User) -> PantryItem:
    item = db.get(PantryItem, item_id)
    if item is None or item.user_id != user.id:
        raise HTTPException(status_code=404, detail="Item not found.")
    return item


@router.get("", response_model=list[PantryOut])
def list_pantry(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return db.scalars(select(PantryItem).where(PantryItem.user_id == user.id).order_by(PantryItem.name)).all()


@router.post("", response_model=PantryOut, status_code=201)
def create_item(data: PantryIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    item = PantryItem(user_id=user.id, **data.model_dump())
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


@router.patch("/{item_id}", response_model=PantryOut)
def update_item(item_id: int, data: PantryUpdate, user: User = Depends(get_current_user),
                db: Session = Depends(get_db)):
    item = get_owned_item(db, item_id, user)
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(item, field, value)
    db.commit()
    db.refresh(item)
    return item


@router.delete("/{item_id}", status_code=204)
def delete_item(item_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.delete(get_owned_item(db, item_id, user))
    db.commit()
    return Response(status_code=204)
