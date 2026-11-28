"""Community recipes: private drafts, publishing, likes, and comments."""
from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Comment, Notification, Recipe, RecipeLike, User
from app.recipe_views import comment_dict, get_owned_recipe, get_published_recipe, recipe_dict
from app.schemas import CommentIn, CommunityRecipeIn, CommunityRecipeUpdate, PublishIn
from app.security import get_current_user

router = APIRouter(tags=["community"])


@router.get("/community/recipes")
def published_feed(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    query = (select(Recipe)
             .where(Recipe.source_type == "community", Recipe.is_published.is_(True))
             .order_by(Recipe.created_at.desc(), Recipe.id.desc()))
    return [recipe_dict(r, user) for r in db.scalars(query)]


@router.get("/community/recipes/mine")
def my_recipes(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Drafts and published recipes owned by the current user only."""
    query = (select(Recipe)
             .where(Recipe.source_type == "community", Recipe.author_user_id == user.id)
             .order_by(Recipe.created_at.desc(), Recipe.id.desc()))
    return [recipe_dict(r, user) for r in db.scalars(query)]


@router.post("/community/recipes", status_code=201)
def create_draft(data: CommunityRecipeIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    recipe = Recipe(source_type="community", source_label="Community recipe", author_user_id=user.id,
                    is_published=False, **data.model_dump())
    db.add(recipe)
    db.commit()
    db.refresh(recipe)
    return recipe_dict(recipe, user)


@router.patch("/community/recipes/{recipe_id}")
def update_recipe(recipe_id: int, data: CommunityRecipeUpdate, user: User = Depends(get_current_user),
                  db: Session = Depends(get_db)):
    recipe = get_owned_recipe(db, recipe_id, user)
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(recipe, field, value)
    db.commit()
    db.refresh(recipe)
    return recipe_dict(recipe, user)


@router.post("/community/recipes/{recipe_id}/publish")
def set_published(recipe_id: int, data: PublishIn, user: User = Depends(get_current_user),
                  db: Session = Depends(get_db)):
    recipe = get_owned_recipe(db, recipe_id, user)
    recipe.is_published = data.is_published
    db.commit()
    db.refresh(recipe)
    return recipe_dict(recipe, user)


@router.delete("/community/recipes/{recipe_id}", status_code=204)
def delete_recipe(recipe_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.delete(get_owned_recipe(db, recipe_id, user))
    db.commit()
    return Response(status_code=204)


# ---------- Likes (one per user per recipe) ----------

@router.post("/community/recipes/{recipe_id}/like")
def like(
    recipe_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    recipe = get_published_recipe(db, recipe_id)

    if not any(l.user_id == user.id for l in recipe.likes):
        db.add(
            RecipeLike(
                user_id=user.id,
                recipe_id=recipe.id,
            )
        )

        if (
            recipe.author_user_id is not None
            and recipe.author_user_id != user.id
        ):
            db.add(
                Notification(
                    recipient_user_id=recipe.author_user_id,
                    actor_user_id=user.id,
                    recipe_id=recipe.id,
                    notification_type="like",
                )
            )

        db.commit()
        db.refresh(recipe)

    return recipe_dict(recipe, user)


@router.delete("/community/recipes/{recipe_id}/like")
def unlike(recipe_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    recipe = get_published_recipe(db, recipe_id)
    existing = db.scalar(select(RecipeLike).where(RecipeLike.user_id == user.id, RecipeLike.recipe_id == recipe.id))
    if existing:
        db.delete(existing)
        db.commit()
        db.refresh(recipe)
    return recipe_dict(recipe, user)


# ---------- Comments ----------

@router.post(
    "/community/recipes/{recipe_id}/comments",
    status_code=201,
)
def add_comment(
    recipe_id: int,
    data: CommentIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    recipe = get_published_recipe(db, recipe_id)

    comment = Comment(
        recipe_id=recipe.id,
        user_id=user.id,
        body=data.body,
    )

    db.add(comment)

    if (
        recipe.author_user_id is not None
        and recipe.author_user_id != user.id
    ):
        db.add(
            Notification(
                recipient_user_id=recipe.author_user_id,
                actor_user_id=user.id,
                recipe_id=recipe.id,
                notification_type="comment",
            )
        )

    db.commit()
    db.refresh(comment)

    return comment_dict(comment)


@router.delete("/comments/{comment_id}", status_code=204)
def delete_comment(comment_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    comment = db.get(Comment, comment_id)
    if comment is None or comment.user_id != user.id:
        raise HTTPException(status_code=404, detail="Comment not found.")
    db.delete(comment)
    db.commit()
    return Response(status_code=204)
