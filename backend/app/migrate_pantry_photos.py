"""Add pantry photo storage without deleting or rewriting pantry items."""
from app.database import engine
from app.models import PantryPhoto


def main():
    print("Database dialect:", engine.dialect.name)
    print("Database:", engine.url.database)
    PantryPhoto.__table__.create(bind=engine, checkfirst=True)
    print("Pantry photo table is ready.")


if __name__ == "__main__":
    main()
