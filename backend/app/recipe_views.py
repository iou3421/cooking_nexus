"""Helpers that turn Recipe rows into the JSON the frontend expects."""
import re

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models import Recipe, User


def normalize(name) -> str:
    """Name-only matching; keep in sync with frontend utils.js."""

    text = " ".join(str(name or "").lower().split())

    if not text:
        return ""

    prefix, sep, word = text.rpartition(" ")

    invariant = {
        "asparagus", "couscous", "hummus", "molasses",
        "citrus", "cress", "watercress", "anise",
        "oats", "grits", "greens", "chives",
        "species", "fish", "rice", "pasta",
        "haggis", "miso"
    }

    if word not in invariant and not word.endswith(
        ("ss", "us", "is")
    ):
        if word in {"tomatoes", "potatoes"}:
            word = word[:-2]

        elif word == "leaves":
            word = "leaf"

        elif re.search(r"[^aeiou]ies$", word):
            word = word[:-3] + "y"

        elif word.endswith(
            ("ches", "shes", "xes", "zzes", "sses")
        ):
            word = word[:-2]

        elif len(word) > 2 and word.endswith("s"):
            word = word[:-1]

    return prefix + sep + word


def can_view(recipe: Recipe, user: User) -> bool:
    """Cookbook recipes are visible to everyone. Community drafts only to their author."""
    if recipe.source_type != "community":
        return True
    return recipe.is_published or recipe.author_user_id == user.id


def get_visible_recipe(db: Session, recipe_id: int, user: User) -> Recipe:
    recipe = db.get(Recipe, recipe_id)
    if recipe is None or not can_view(recipe, user):
        raise HTTPException(status_code=404, detail="Recipe not found.")
    return recipe


def get_owned_recipe(db: Session, recipe_id: int, user: User) -> Recipe:
    recipe = db.get(Recipe, recipe_id)
    if recipe is None or recipe.source_type != "community" or recipe.author_user_id != user.id:
        # 404 (not 403) so users can't tell whether someone else's draft exists.
        raise HTTPException(status_code=404, detail="Recipe not found.")
    return recipe


def get_published_recipe(db: Session, recipe_id: int) -> Recipe:
    recipe = db.get(Recipe, recipe_id)
    if recipe is None or recipe.source_type != "community" or not recipe.is_published:
        raise HTTPException(status_code=404, detail="Recipe not found.")
    return recipe


def comment_dict(comment) -> dict:
    return {
        "id": comment.id,
        "user_id": comment.user_id,
        "author_name": comment.user.display_name,
        "body": comment.body,
        "created_at": comment.created_at.isoformat(),
    }


def recipe_dict(recipe: Recipe, user: User) -> dict:
    data = {
        "id": recipe.id,
        "title": recipe.title,
        "description": recipe.description,
        "source_type": recipe.source_type,
        "source_label": recipe.source_label,
        "prep_time_minutes": recipe.prep_time_minutes,
        "cost_band": recipe.cost_band,
        "dietary_tags": recipe.dietary_tags or [],
        "image_url": recipe.image_url,
        "ingredients": recipe.ingredients or [],
        "instructions": recipe.instructions or [],
    }
    if recipe.source_type == "community":
        data.update({
            "author_user_id": recipe.author_user_id,
            "author_name": recipe.author.display_name if recipe.author else "Unknown",
            "is_published": recipe.is_published,
            "like_count": len(recipe.likes),
            "liked_by_me": any(like.user_id == user.id for like in recipe.likes),
            "comments": [comment_dict(c) for c in recipe.comments],
        })
    return data
