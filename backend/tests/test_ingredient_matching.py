import pytest
from app.recipe_views import normalize


@pytest.mark.parametrize("left,right", [
    ("Tomatoes", "tomato"),
    ("potatoes", "potato"),
    ("cheeses", "cheese"),
    ("berries", "berry"),
    ("chicken  breasts", "chicken breast"),
    ("bay leaves", "bay leaf"),
    ("hummus", "hummus"),
])
def test_equivalent_ingredient_names(left, right):
    assert normalize(left) == normalize(right)


@pytest.mark.parametrize("left,right", [
    ("garlic powder", "garlic"),
    ("rice", "rice flour"),
    ("molasses", "molass"),
    ("bass", "bas"),
])
def test_distinct_ingredient_names(left, right):
    assert normalize(left) != normalize(right)