"""Pantry photo feature: isolated SQLite API and migration tests."""
from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import create_engine, inspect, select
from sqlalchemy.orm import Session

from app import pantry_images
from app.database import Base, engine, SessionLocal
from app.main import app
from app.models import PantryItem, PantryPhoto, User


@pytest.fixture(autouse=True)
def fresh_database():
    assert engine.dialect.name == "sqlite"
    assert engine.url.database == "./test.db"
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield


def client_for(name):
    client = TestClient(app)
    credentials = {"email": f"{name}@example.com", "password": "TestPassword123"}
    assert client.post("/auth/register", json={**credentials, "display_name": name}).status_code == 201
    assert client.post("/auth/login", json=credentials).status_code == 200
    return client


def item_for(client, name="Tomatoes"):
    result = client.post("/pantry", json={"name": name, "quantity": 2})
    assert result.status_code == 201
    return result.json()


def photo_bytes(fmt="PNG", color="red", size=(800, 600)):
    stream = BytesIO()
    image = Image.new("RGB", size, color)
    exif = image.getexif()
    exif[270] = "private metadata"
    image.save(stream, format=fmt, exif=exif.tobytes())
    return stream.getvalue()


def upload(client, item_id, data=None, content_type="image/png", **headers):
    return client.post(f"/pantry/{item_id}/photo",
                       content=photo_bytes() if data is None else data,
                       headers={"Content-Type": content_type, **headers})


def test_library_and_old_style_item():
    client = client_for("alice")
    item = item_for(client)
    assert item["image_key"] is None and item["has_custom_photo"] is False
    library = client.get("/pantry/image-library").json()
    keys = [entry["key"] for entry in library]
    assert len(keys) == len(set(keys)) >= 100
    assert "tomato" in keys
    result = client.post(f"/pantry/{item['id']}/photo/library", json={"image_key": "tomato"})
    assert result.status_code == 200
    assert result.json()["image_key"] == "tomato"
    assert result.json()["has_custom_photo"] is False
    assert client.get("/pantry").json()[0]["image_key"] == "tomato"
    assert client.get(f"/pantry/{item['id']}/photo").status_code == 404
    assert client.post(f"/pantry/{item['id']}/photo/library",
                       json={"image_key": "../../other"}).status_code == 422
    assert client.get("/pantry").json()[0]["image_key"] == "tomato"


@pytest.mark.parametrize(("fmt", "media"), [
    ("PNG", "image/png"), ("JPEG", "image/jpeg"), ("WEBP", "image/webp"),
])
def test_upload_normalizes_and_strips_metadata(fmt, media):
    client = client_for("alice")
    item = item_for(client)
    result = upload(client, item["id"], photo_bytes(fmt), media)
    assert result.status_code == 200
    assert result.json()["has_custom_photo"] is True
    assert result.json()["image_key"] is None
    assert "image_data" not in result.json()
    get = client.get(f"/pantry/{item['id']}/photo")
    assert get.status_code == 200
    assert get.headers["content-type"] == "image/jpeg"
    assert get.headers["cache-control"] == "private, no-store"
    assert get.headers["x-content-type-options"] == "nosniff"
    assert len(get.content) <= pantry_images.MAX_STORED_BYTES
    with Image.open(BytesIO(get.content)) as image:
        assert max(image.size) <= 512
        assert not image.getexif()


def test_cross_account_and_anonymous():
    alice, bob = client_for("alice"), client_for("bob")
    item = item_for(alice)
    assert upload(alice, item["id"]).status_code == 200
    path = f"/pantry/{item['id']}/photo"
    for client, expected in [(bob, 404), (TestClient(app), 401)]:
        assert client.get(path).status_code == expected
        assert upload(client, item["id"]).status_code == expected
        assert client.post(path + "/library", json={"image_key": "rice"}).status_code == expected
        assert client.delete(path).status_code == expected
    assert client_for("charlie").get("/pantry").json() == []
    assert TestClient(app).get("/pantry/image-library").status_code == 401
    assert alice.get(path).status_code == 200
    assert upload(alice, item["id"], Origin="https://evil.example").status_code == 403


def test_same_ingredient_different_photos():
    alice, bob = client_for("alice"), client_for("bob")
    a, b = item_for(alice), item_for(bob)
    assert upload(alice, a["id"], photo_bytes(color="red")).status_code == 200
    assert upload(bob, b["id"], photo_bytes(color="blue")).status_code == 200
    assert alice.get(f"/pantry/{a['id']}/photo").content != bob.get(f"/pantry/{b['id']}/photo").content


def test_invalid_upload_preserves_previous_photo(monkeypatch):
    client = client_for("alice")
    item = item_for(client)
    assert upload(client, item["id"]).status_code == 200
    path = f"/pantry/{item['id']}/photo"
    before = client.get(path).content
    assert upload(client, item["id"], b"<svg/>", "image/svg+xml").status_code == 415
    assert upload(client, item["id"], b"not an image").status_code == 422
    assert upload(client, item["id"], photo_bytes("JPEG"), "image/png").status_code == 415
    assert upload(client, item["id"], b"x" * (pantry_images.MAX_UPLOAD_BYTES + 1)).status_code == 413
    monkeypatch.setattr(pantry_images, "MAX_PIXELS", 100)
    assert upload(client, item["id"]).status_code == 413
    assert client.get(path).content == before


def test_quota_replacement_and_release(monkeypatch):
    monkeypatch.setattr(pantry_images, "MAX_CUSTOM_PHOTOS", 1)
    client = client_for("alice")
    a, b = item_for(client), item_for(client, "Rice")
    assert upload(client, a["id"]).status_code == 200
    assert upload(client, a["id"], photo_bytes(color="blue")).status_code == 200
    assert upload(client, b["id"]).status_code == 409
    assert client.post(f"/pantry/{a['id']}/photo/library", json={"image_key": "tomato"}).status_code == 200
    assert upload(client, b["id"]).status_code == 200
    assert client.delete(f"/pantry/{b['id']}/photo").json()["has_custom_photo"] is False
    assert client.get(f"/pantry/{b['id']}/photo").status_code == 404
    assert upload(client, a["id"]).status_code == 200
    assert client.delete(f"/pantry/{a['id']}").status_code == 204
    with SessionLocal() as db:
        assert db.get(PantryPhoto, a["id"]) is None


def test_additive_migration_preserves_existing_pantry(tmp_path, monkeypatch):
    from app import migrate_pantry_photos
    old_engine = create_engine(f"sqlite:///{tmp_path / 'old.db'}")
    User.__table__.create(old_engine)
    PantryItem.__table__.create(old_engine)
    with Session(old_engine) as db:
        user = User(email="legacy@example.com", display_name="Legacy",
                    password_hash="not-used", dietary_preferences=[])
        db.add(user)
        db.flush()
        db.add(PantryItem(user_id=user.id, name="Rice", quantity=2, unit="kg"))
        db.commit()
    assert "pantry_photos" not in inspect(old_engine).get_table_names()
    monkeypatch.setattr(migrate_pantry_photos, "engine", old_engine)
    migrate_pantry_photos.main()
    migrate_pantry_photos.main()
    with Session(old_engine) as db:
        item = db.scalar(select(PantryItem))
        assert item.name == "Rice" and item.quantity == 2
        assert item.photo is None
    old_engine.dispose()
