import pytest

from sqlalchemy import create_engine, select, event
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from app.database import Base
from app.models import Recipe
from app.import_cookbook import (
    import_recipes,
    SOURCE_LABEL,
)


@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:")

    @event.listens_for(engine, "connect")
    def configure_transaction(dbapi_connection, record):
        dbapi_connection.isolation_level = None

    @event.listens_for(engine, "begin")
    def begin_transaction(connection):
        connection.exec_driver_sql("BEGIN")

    Base.metadata.create_all(bind=engine)

    with Session(engine, autoflush=False) as session:
        yield session

    engine.dispose()

def make_recipe(title):
    return {
        "title": title,
        "description": "Test cookbook recipe",
        "ingredients": [
            {"name": "Rice"},
            {"name": "Salt"}
        ],
        "instructions": [
            "Mix ingredients.",
            "Cook until ready."
        ],
        "dietary_tags": [],
        "prep_time_minutes": 20,
        "cost_band": None,
    }


def saved_titles(db):
    return set(
        db.scalars(
            select(Recipe.title).where(
                Recipe.source_type == "cookbook",
                Recipe.source_label == SOURCE_LABEL,
            )
        ).all()
    )

def test_import_valid_recipes(db):
    recipes = [
        make_recipe("Chicken Soup"),
        make_recipe("Tomato Salad"),
        make_recipe("Rice Pudding"),
    ]

    result = import_recipes(db, recipes)

    assert result == {
        "added": 3,
        "duplicates": 0,
        "skipped": 0,
        "failed": 0,
    }

    assert saved_titles(db) == {
        "Chicken Soup",
        "Tomato Salad",
        "Rice Pudding",
    }



@pytest.mark.parametrize("failure_index", [0, 1, 2])
def test_failed_recipe_preserves_valid_recipes(
    db, failure_index, monkeypatch
):
    recipes = [
        make_recipe("Recipe A"),
        make_recipe("Recipe B"),
        make_recipe("Recipe C"),
    ]

    failed_title = recipes[failure_index]["title"]

    original_flush = db.flush

    def failing_flush(*args, **kwargs):
        for item in db.new:
            if (
                isinstance(item, Recipe)
                and item.title == failed_title
            ):
                raise IntegrityError(
                    "INSERT",
                    {},
                    Exception("Simulated recipe failure")
                )

        return original_flush(*args, **kwargs)

    monkeypatch.setattr(db, "flush", failing_flush)

    result = import_recipes(db, recipes)

    expected_titles = {
        recipe["title"] for recipe in recipes
    }

    expected_titles.remove(failed_title)

    assert result["added"] == 2
    assert result["failed"] == 1
    assert saved_titles(db) == expected_titles

def test_duplicate_recipes_not_imported(db):
    recipe = make_recipe("Tomato Soup")

    first = import_recipes(db, [recipe])

    second = import_recipes(db, [recipe])

    assert first["added"] == 1
    assert second["added"] == 0
    assert second["duplicates"] == 1

    assert saved_titles(db) == {
        "Tomato Soup"
    }

def test_duplicates_in_same_batch(db):
    recipe = make_recipe("Rice Soup")

    result = import_recipes(
        db,
        [recipe, recipe, recipe]
    )

    assert result["added"] == 1
    assert result["duplicates"] == 2

    assert saved_titles(db) == {
        "Rice Soup"
    }


def test_invalid_recipes_are_skipped(db):
    no_title = make_recipe("")

    no_ingredients = make_recipe("Invalid A")
    no_ingredients["ingredients"] = []

    no_instructions = make_recipe("Invalid B")
    no_instructions["instructions"] = []

    result = import_recipes(
        db,
        [
            no_title,
            no_ingredients,
            no_instructions,
            None,
            make_recipe("Valid Recipe"),
        ]
    )

    assert result["added"] == 1
    assert result["skipped"] == 4
    assert result["failed"] == 0

    assert saved_titles(db) == {
        "Valid Recipe"
    }


def test_imported_recipes_remain_unpublished(db):
    import_recipes(
        db,
        [make_recipe("Private Recipe")]
    )

    recipe = db.scalar(
        select(Recipe).where(
            Recipe.title == "Private Recipe"
        )
    )

    assert recipe.is_published is False
    assert recipe.source_type == "cookbook"
    assert recipe.source_label == SOURCE_LABEL
    assert recipe.author_user_id is None

def test_commit_failure_does_not_report_success(
    db, monkeypatch
):
    def failing_commit():
        raise RuntimeError(
            "Simulated commit failure"
        )

    monkeypatch.setattr(
        db,
        "commit",
        failing_commit
    )

    with pytest.raises(
        RuntimeError,
        match="Simulated commit failure"
    ):
        import_recipes(
            db,
            [make_recipe("Uncommitted Recipe")]
        )

    db.rollback()

    assert saved_titles(db) == set()

