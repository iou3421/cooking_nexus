"""Load demo data:  python -m app.seed

Adds the frontend's sample recipes, a demo account with a pantry, and a few
published community posts. Safe to run more than once (skips existing data).

Local SQLite demo login: demo@cookingnexus.local / demo-password"""


import json
import secrets
from datetime import date, timedelta
from pathlib import Path

from sqlalchemy import select

from app.database import Base, SessionLocal, engine
from app.models import Comment, PantryItem, Recipe, RecipeLike, User
from app.security import hash_password

DATA = json.loads((Path(__file__).parent / "seed_data.json").read_text(encoding="utf-8"))
DEMO_EMAIL = "demo@cookingnexus.local"
DEMO_PASSWORD = "demo-password"
# Days until each demo pantry item expires (None = no date). Matches the frontend demo.
PANTRY_EXPIRY_DAYS = [None, 2, -1, 8, 4, 3, 5]


def get_or_create_user(db, email, name, password):
    user = db.scalar(select(User).where(User.email == email))
    if user is None:
        user = User(email=email, display_name=name, password_hash=hash_password(password), dietary_preferences=[])
        db.add(user)
        db.flush()
    return user


def main():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        if db.scalar(select(Recipe).where(Recipe.source_type == "sample")):
            print("Sample data already loaded. Nothing to do.")
            return

        for r in DATA["recipes"]:
            db.add(Recipe(**r, is_published=False))

        demo_password = (DEMO_PASSWORD if engine.dialect.name == "sqlite"else secrets.token_urlsafe(32))
        demo = get_or_create_user(db,DEMO_EMAIL,"Demo Cook",demo_password)



        for item, days in zip(DATA["pantry"], PANTRY_EXPIRY_DAYS):
            expires = date.today() + timedelta(days=days) if days is not None else None
            db.add(PantryItem(user_id=demo.id, expiration_date=expires, **item))

        # Community sample accounts receive cryptographically secure random passwords.
        authors = {}
        for post in DATA["posts"]:
            name = post["author_name"]
            if name not in authors:
                authors[name] = get_or_create_user(db,f"{name.lower()}@cookingnexus.local",name,secrets.token_urlsafe(32))
            fields = {k: v for k, v in post.items() if k not in ("author_name", "comments", "is_published")}
            recipe = Recipe(**fields, source_type="community", author_user_id=authors[name].id, is_published=True,
                            source_label="Community recipe")
            db.add(recipe)
            db.flush()
            for c in post["comments"]:
                commenter = authors.get(c["author_name"]) or get_or_create_user(db,f"{c['author_name'].lower()}@cookingnexus.local",c["author_name"],secrets.token_urlsafe(32))
                authors[c["author_name"]] = commenter
                db.add(Comment(recipe_id=recipe.id, user_id=commenter.id, body=c["body"]))
            # A like from every other sample author, so the feed isn't empty.
            for other in authors.values():
                if other.id != recipe.author_user_id:
                    db.add(RecipeLike(user_id=other.id, recipe_id=recipe.id))

        db.commit()
        print("Loaded sample data successfully.")

        if engine.dialect.name == "sqlite":
            print(f"Local demo login: {DEMO_EMAIL} / {DEMO_PASSWORD}")

    finally:
        db.close()


if __name__ == "__main__":
    main()
