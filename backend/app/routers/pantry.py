"""Pantry items. Every query is filtered by the logged-in user."""
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload
from starlette.concurrency import run_in_threadpool

from app.database import get_db
from app.models import PantryItem, PantryPhoto, User
from app.pantry_catalog import CATALOG, CATALOG_KEYS
from app import pantry_images
from app.schemas import PantryIn, PantryLibraryIn, PantryOut, PantryUpdate
from app.security import get_current_user

router = APIRouter(prefix="/pantry", tags=["pantry"])


def get_owned_item(db: Session, item_id: int, user: User) -> PantryItem:
    item = db.get(PantryItem, item_id)
    if item is None or item.user_id != user.id:
        raise HTTPException(status_code=404, detail="Item not found.")
    return item


@router.get("", response_model=list[PantryOut])
def list_pantry(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return db.scalars(
        select(PantryItem).options(selectinload(PantryItem.photo))
        .where(PantryItem.user_id == user.id).order_by(PantryItem.name)
    ).all()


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
    lock_photo_changes(db, user)
    db.delete(get_owned_item(db, item_id, user))
    db.commit()
    return Response(status_code=204)



def lock_photo_changes(db: Session, user: User) -> None:
    # PostgreSQL serializes photo mutations per owner so concurrent uploads
    # cannot both pass the quota check. SQLite is the local development store.
    db.execute(select(User.id).where(User.id == user.id).with_for_update()).scalar_one()


@router.get("/image-library")
def image_library(user: User = Depends(get_current_user)):
    return CATALOG


def assign_photo(item: PantryItem, *, library_key=None, image_data=None):
    if item.photo is None:
        item.photo = PantryPhoto()
    item.photo.library_key = library_key
    item.photo.image_data = image_data


@router.post("/{item_id}/photo/library", response_model=PantryOut)
def select_library_photo(item_id: int, data: PantryLibraryIn,
                         user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    lock_photo_changes(db, user)
    item = get_owned_item(db, item_id, user)
    if data.image_key not in CATALOG_KEYS:
        raise HTTPException(422, "Unknown library image.")
    assign_photo(item, library_key=data.image_key)
    db.commit()
    db.refresh(item)
    return item


@router.post("/{item_id}/photo", response_model=PantryOut)
async def upload_photo(item_id: int, request: Request,
                       user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    # Check ownership before reading or decoding the upload.
    await run_in_threadpool(get_owned_item, db, item_id, user)
    media_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    if media_type not in pantry_images.FORMATS:
        raise HTTPException(415, "Use a JPEG, PNG or WebP image.")
    raw = bytearray()
    async for chunk in request.stream():
        if len(raw) + len(chunk) > pantry_images.MAX_UPLOAD_BYTES:
            raise HTTPException(413, "Photo exceeds 2 MiB.")
        raw.extend(chunk)
    image = await run_in_threadpool(pantry_images.normalize_photo, bytes(raw), media_type)

    def store():
        lock_photo_changes(db, user)
        # Recheck ownership/existence after upload and lock.
        db.expire_all()
        item = get_owned_item(db, item_id, user)
        if not item.has_custom_photo:
            count = db.scalar(
                select(func.count()).select_from(PantryPhoto)
                .join(PantryItem, PantryItem.id == PantryPhoto.pantry_item_id)
                .where(PantryItem.user_id == user.id, PantryPhoto.library_key.is_(None))
            )
            if count >= pantry_images.MAX_CUSTOM_PHOTOS:
                raise HTTPException(409, "Custom photo quota reached.")
        assign_photo(item, image_data=image)
        db.commit()
        db.refresh(item)
        return PantryOut.model_validate(item)

    return await run_in_threadpool(store)


@router.get("/{item_id}/photo")
def get_photo(item_id: int, user: User = Depends(get_current_user),
              db: Session = Depends(get_db)):
    item = get_owned_item(db, item_id, user)
    if not item.has_custom_photo or item.photo.image_data is None:
        raise HTTPException(404, "Photo not found.")
    return Response(
        content=item.photo.image_data, media_type="image/jpeg",
        headers={"Cache-Control": "private, no-store",
                 "X-Content-Type-Options": "nosniff"},
    )


@router.delete("/{item_id}/photo", response_model=PantryOut)
def delete_photo(item_id: int, user: User = Depends(get_current_user),
                 db: Session = Depends(get_db)):
    lock_photo_changes(db, user)
    item = get_owned_item(db, item_id, user)
    item.photo = None
    db.commit()
    db.refresh(item)
    return item
