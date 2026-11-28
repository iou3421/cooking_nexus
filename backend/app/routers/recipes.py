"""Recipe discovery, recipe details, and favorites."""
from fastapi import APIRouter, Depends, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import config
from app.database import get_db
from app.models import Favorite, PantryItem, Recipe, User
from app.recipe_intel import llm_adapter, retrieval
from app.recipe_views import can_view, get_visible_recipe, normalize, recipe_dict
from app.schemas import DiscoverIn
from app.security import get_current_user

router = APIRouter(tags=["recipes"])


@router.post("/recipes/discover")
def discover(data: DiscoverIn, response: Response, user: User = Depends(get_current_user),
             db: Session = Depends(get_db)):
    """Cookbook/sample recipe discovery.

    1. retrieval.rank() filters the stored recipes and orders them by how much of
       each recipe the user's pantry covers. No AI; every result is a real recipe.
    2. If LLM_ENABLED, the local model writes a one-line `reason` for the top few.
       It cannot add, remove or reorder recipes, and if it fails the results are
       returned without reasons. The header X-AI-Status says what happened.
    """
    recipes = db.scalars(select(Recipe).where(Recipe.source_type != "community").order_by(Recipe.id)).all()
    pantry = {normalize(p.name) for p in db.scalars(select(PantryItem).where(PantryItem.user_id == user.id))}
    ranked = retrieval.rank(recipes, pantry, data.search, data.dietary_tags, data.quick, data.budget)

    # Only recipes that share at least one pantry item are worth explaining.
    to_explain = [c for c in ranked if c.have_count > 0][: config.LLM_TOP_N]
    filters = list(data.dietary_tags) + (["quick (30 minutes or less)"] if data.quick else []) \
        + (["low cost"] if data.budget else [])
    reasons, status = llm_adapter.explain(
        [{"id": c.recipe.id, "title": c.recipe.title, "have": c.have,
          "missing": [m.get("name", "") for m in c.missing]} for c in to_explain],
        filters,
    )
    response.headers["X-AI-Status"] = status

    results = []
    for c in ranked:
        item = recipe_dict(c.recipe, user)
        item["missing_ingredients"] = c.missing
        item["have_count"] = c.have_count
        if c.recipe.id in reasons:
            item["reason"] = reasons[c.recipe.id]
        results.append(item)
    return results


@router.get("/recipes/{recipe_id}")
def get_recipe(recipe_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return recipe_dict(get_visible_recipe(db, recipe_id, user), user)


# ---------- Favorites ----------

@router.get("/favorites")
def list_favorites(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    favorites = db.scalars(select(Favorite).where(Favorite.user_id == user.id).order_by(Favorite.id.desc()))
    # Skip recipes the user can no longer see (e.g. a draft its author made private).
    return [recipe_dict(f.recipe, user) for f in favorites if can_view(f.recipe, user)]


@router.post("/favorites/{recipe_id}", status_code=201)
def add_favorite(recipe_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    get_visible_recipe(db, recipe_id, user)
    exists = db.scalar(select(Favorite).where(Favorite.user_id == user.id, Favorite.recipe_id == recipe_id))
    if not exists:
        db.add(Favorite(user_id=user.id, recipe_id=recipe_id))
        db.commit()
    return {"ok": True}


@router.delete("/favorites/{recipe_id}", status_code=204)
def remove_favorite(recipe_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    favorite = db.scalar(select(Favorite).where(Favorite.user_id == user.id, Favorite.recipe_id == recipe_id))
    if favorite:
        db.delete(favorite)
        db.commit()
    return Response(status_code=204)
