import argparse
import json
from sqlalchemy.exc import DataError, IntegrityError, StatementError
from pathlib import Path

from sqlalchemy import select

from app.database import SessionLocal
from app.models import Recipe


SOURCE_LABEL = "Practical Cooking and Serving — Janet McKenzie Hill (1919)"


def clean_ingredients(values):
    result = []

    for item in values or []:
        if isinstance(item, dict):
            name = str(item.get("name", "")).strip()
        else:
            name = str(item).strip()

        if name:
            result.append({"name": name})

    return result


def clean_instructions(values):
    if not values:
        return []

    if isinstance(values, str):
        return [values.strip()] if values.strip() else []

    return [
        str(value).strip()
        for value in values
        if str(value).strip()
    ]


def import_recipes(db, recipes):
    """Import recipes while isolating individual failures."""

    added = 0
    duplicates = 0
    skipped = 0
    failed = 0

    for data in recipes:

        if not isinstance(data, dict):
            skipped += 1
            continue

        title = str(data.get("title", "")).strip()

        try:
            if should_skip(data):
                skipped += 1
                continue

            existing = db.scalar(
                select(Recipe).where(
                    Recipe.source_type == "cookbook",
                    Recipe.source_label == SOURCE_LABEL,
                    Recipe.title == title,
                )
            )

            if existing:
                duplicates += 1
                continue

            with db.begin_nested():

                recipe = Recipe(
                    source_type="cookbook",
                    source_label=SOURCE_LABEL,

                    author_user_id=None,

                    title=title,

                    description=str(
                        data.get("description", "")
                    ).strip(),

                    image_url=None,

                    ingredients=clean_ingredients(
                        data.get("ingredients")
                    ),

                    instructions=clean_instructions(
                        data.get("instructions")
                    ),

                    dietary_tags=data.get(
                        "dietary_tags", []
                    ) or [],

                    prep_time_minutes=data.get(
                        "prep_time_minutes"
                    ),

                    cost_band=data.get(
                        "cost_band"
                    ),

                    is_published=False,
                )

                db.add(recipe)
                db.flush()

            added += 1

        except (DataError, IntegrityError, StatementError,
                ValueError, TypeError) as exc:

            failed += 1

            print(f"FAILED: {title}")
            print(f"  {exc}")

    db.commit()

    return {
        "added": added,
        "duplicates": duplicates,
        "skipped": skipped,
        "failed": failed,
    }

def should_skip(data):
    title = str(data.get("title", "")).strip()

    if not title:
        return True

    # Known OCR junk / obviously invalid headings
    bad_titles = {
        'Cook Book")',
        "Cook Book",
    }

    if title in bad_titles:
        return True

    ingredients = clean_ingredients(data.get("ingredients"))
    instructions = clean_instructions(data.get("instructions"))

    if not ingredients:
        return True

    if not instructions:
        return True

    return False


def main():
    parser = argparse.ArgumentParser(
        description="Import parsed cookbook recipes into Cooking Nexus."
    )

    parser.add_argument(
        "json_file",
        help="Path to practical_cooking.json"
    )

    args = parser.parse_args()

    json_path = Path(args.json_file)

    if not json_path.exists():
        print(f"File not found: {json_path}")
        raise SystemExit(1)

    recipes = json.loads(
        json_path.read_text(encoding="utf-8")
    )

    db = SessionLocal()

    added = 0
    duplicates = 0
    skipped = 0
    failed = 0

    try:
        for data in recipes:

            if should_skip(data):
                skipped += 1
                continue

            title = str(data["title"]).strip()

            existing = db.scalar(
                select(Recipe).where(
                    Recipe.source_type == "cookbook",
                    Recipe.source_label == SOURCE_LABEL,
                    Recipe.title == title,
                )
            )

            if existing:
                duplicates += 1
                continue

            try:
                recipe = Recipe(
                    source_type="cookbook",
                    source_label=SOURCE_LABEL,

                    author_user_id=None,

                    title=title,
                    description=str(
                        data.get("description", "")
                    ).strip(),

                    image_url=None,

                    ingredients=clean_ingredients(
                        data.get("ingredients")
                    ),

                    instructions=clean_instructions(
                        data.get("instructions")
                    ),

                    dietary_tags=data.get(
                        "dietary_tags", []
                    ) or [],

                    prep_time_minutes=data.get(
                        "prep_time_minutes"
                    ),

                    cost_band=data.get(
                        "cost_band"
                    ),

                    is_published=False,
                )

                db.add(recipe)
                db.flush()

                added += 1

            except Exception as exc:
                failed += 1
                print(f"FAILED: {title}")
                print(f"  {exc}")

                db.rollback()

        db.commit()

    finally:
        db.close()

    print()
    print("=================================")
    print("Cooking Nexus cookbook import")
    print("=================================")
    print(f"Input recipes: {len(recipes)}")
    print(f"Added:         {added}")
    print(f"Duplicates:    {duplicates}")
    print(f"Skipped:       {skipped}")
    print(f"Failed:        {failed}")
    print("=================================")


if __name__ == "__main__":
    main()