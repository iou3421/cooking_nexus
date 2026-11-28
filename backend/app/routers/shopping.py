"""Shopping list. Every query is filtered by the logged-in user."""
from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import ShoppingListItem, User
from app.schemas import ShoppingIn, ShoppingOut, ShoppingUpdate
from app.security import get_current_user

router = APIRouter(prefix="/shopping-list", tags=["shopping list"])


def get_owned_item(db: Session, item_id: int, user: User) -> ShoppingListItem:
    item = db.get(ShoppingListItem, item_id)
    if item is None or item.user_id != user.id:
        raise HTTPException(status_code=404, detail="Item not found.")
    return item


@router.get("", response_model=list[ShoppingOut])
def list_items(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    query = select(ShoppingListItem).where(ShoppingListItem.user_id == user.id).order_by(ShoppingListItem.id)
    return db.scalars(query).all()


@router.post("", response_model=ShoppingOut, status_code=201)
def create_item(data: ShoppingIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    item = ShoppingListItem(user_id=user.id, is_checked=False, **data.model_dump())
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


@router.patch("/{item_id}", response_model=ShoppingOut)
def update_item(item_id: int, data: ShoppingUpdate, user: User = Depends(get_current_user),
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
