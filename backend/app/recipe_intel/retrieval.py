"""Step 1 of discovery: filter stored recipes and rank them by pantry overlap.

Pure Python, no AI, no network. This is the part that decides WHICH recipes are
shown and in WHAT order, so results are always real stored recipes. It is also
the fallback when the local model is off or fails.
"""
from dataclasses import dataclass

from app.models import Recipe
from app.recipe_views import normalize


@dataclass
class Candidate:
    recipe: Recipe
    have: list[str]       # ingredient names the user already has
    missing: list[dict]   # ingredient dicts the user is missing (same shape the frontend uses)
    total: int            # number of ingredients in the recipe

    @property
    def have_count(self) -> int:
        return len(self.have)

    @property
    def fraction(self) -> float:
        return len(self.have) / self.total if self.total else 0.0


def matches_filters(recipe: Recipe, search: str, dietary_tags: list[str], quick: bool, budget: bool) -> bool:
    """The same filter rules the app already had. Unknown metadata never counts as a match."""
    names = [i.get("name", "") for i in recipe.ingredients or []]
    if search and search.lower() not in f"{recipe.title} {' '.join(names)}".lower():
        return False
    if any(tag not in (recipe.dietary_tags or []) for tag in dietary_tags):
        return False
    if quick and (recipe.prep_time_minutes or 999) > 30:
        return False
    if budget and recipe.cost_band != "low":
        return False
    return True


def score(recipe: Recipe, pantry: set[str]) -> Candidate:
    """Split a recipe's ingredients into what the user has and what is missing."""
    have, missing = [], []
    ingredients = recipe.ingredients or []
    for ingredient in ingredients:
        if normalize(ingredient.get("name")) in pantry:
            have.append(ingredient.get("name", ""))
        else:
            missing.append(ingredient)
    return Candidate(recipe=recipe, have=have, missing=missing, total=len(ingredients))


def rank(recipes: list[Recipe], pantry: set[str], search: str = "", dietary_tags: list[str] | None = None,
         quick: bool = False, budget: bool = False) -> list[Candidate]:
    """Filter, then sort best first: highest share of ingredients owned, then most owned, then oldest."""
    dietary_tags = dietary_tags or []
    candidates = [score(r, pantry) for r in recipes if matches_filters(r, search, dietary_tags, quick, budget)]
    candidates.sort(key=lambda c: (-c.fraction, -c.have_count, c.recipe.id))
    return candidates
