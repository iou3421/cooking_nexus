"""Run with:  pytest
Uses a separate throwaway SQLite database, so it never touches real data."""
import os

os.environ["DATABASE_URL"] = "sqlite:///./test.db"
os.environ["JWT_SECRET"] = "test-secret-that-is-at-least-32-bytes-long"

import pytest
from fastapi.testclient import TestClient

from app.database import Base, engine
from app.main import app
from app.seed import main as seed


@pytest.fixture(autouse=True)
def fresh_db():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    seed()
    yield


def make_user(email="a@test.com", name="Alice"):
    client = TestClient(app)
    r = client.post("/auth/register", json={"email": email, "password": "password123", "display_name": name})
    assert r.status_code == 201
    r = client.post("/auth/login", json={"email": email, "password": "password123"})
    assert r.status_code == 200
    return client


# ---------- Auth ----------

def test_register_login_me_logout():
    client = make_user()
    me = client.get("/me").json()
    assert me["email"] == "a@test.com" and me["dietary_preferences"] == []
    assert "password_hash" not in me
    assert client.post("/auth/logout").status_code == 204
    assert client.get("/me").status_code == 401


def test_logout_invalidates_old_cookie():
    client = make_user()
    stolen = client.cookies.get("cn_session")
    client.post("/auth/logout")
    other = TestClient(app, cookies={"cn_session": stolen})
    assert other.get("/me").status_code == 401


def test_wrong_password_and_duplicate_email():
    make_user()
    client = TestClient(app)
    assert client.post("/auth/login", json={"email": "a@test.com", "password": "wrong-pass"}).status_code == 401
    r = client.post("/auth/register", json={"email": "A@test.com", "password": "password123", "display_name": "X"})
    assert r.status_code == 409


def test_short_password_rejected():
    r = TestClient(app).post("/auth/register", json={"email": "b@test.com", "password": "short", "display_name": "B"})
    assert r.status_code == 422


def test_routes_require_login():
    client = TestClient(app)
    for path in ["/me", "/pantry", "/favorites", "/shopping-list", "/community/recipes"]:
        assert client.get(path).status_code == 401


def test_update_profile():
    client = make_user()
    r = client.patch("/me", json={"display_name": "Chef A", "dietary_preferences": ["Vegetarian"]})
    assert r.json()["display_name"] == "Chef A" and r.json()["dietary_preferences"] == ["Vegetarian"]


def test_foreign_origin_blocked():
    client = make_user()
    r = client.post("/pantry", json={"name": "Rice", "quantity": 1}, headers={"Origin": "https://evil.example"})
    assert r.status_code == 403
    r = client.post("/pantry", json={"name": "Rice", "quantity": 1}, headers={"Origin": "http://localhost:5173"})
    assert r.status_code == 201


# ---------- Pantry ----------

def test_pantry_crud_and_null_expiration():
    client = make_user()
    item = client.post("/pantry", json={"name": "Milk", "quantity": 1, "unit": "gal"}).json()
    assert item["expiration_date"] is None
    item = client.patch(f"/pantry/{item['id']}", json={"expiration_date": "2026-12-01"}).json()
    assert item["expiration_date"] == "2026-12-01"
    item = client.patch(f"/pantry/{item['id']}", json={"expiration_date": None}).json()
    assert item["expiration_date"] is None
    assert client.patch(f"/pantry/{item['id']}", json={"quantity": 0}).status_code == 422
    assert client.patch(f"/pantry/{item['id']}", json={"name": None}).status_code == 422
    assert client.delete(f"/pantry/{item['id']}").status_code == 204
    assert client.get("/pantry").json() == []


def test_pantry_is_private():
    alice, bob = make_user(), make_user("b@test.com", "Bob")
    item = alice.post("/pantry", json={"name": "Rice", "quantity": 2}).json()
    assert bob.get("/pantry").json() == []
    assert bob.patch(f"/pantry/{item['id']}", json={"quantity": 9}).status_code == 404
    assert bob.delete(f"/pantry/{item['id']}").status_code == 404
    # Client-supplied user_id is ignored.
    own = bob.post("/pantry", json={"name": "Eggs", "quantity": 1, "user_id": item["user_id"]}).json()
    assert own["user_id"] != item["user_id"]


# ---------- Recipes & favorites ----------

def test_discover_filters():
    client = make_user()
    everything = client.post("/recipes/discover", json={}).json()
    assert len(everything) == 6
    assert all(r["source_type"] == "sample" for r in everything)
    vegan = client.post("/recipes/discover", json={"dietary_tags": ["Vegan"]}).json()
    assert vegan and all("Vegan" in r["dietary_tags"] for r in vegan)
    quick = client.post("/recipes/discover", json={"quick": True}).json()
    assert all(r["prep_time_minutes"] <= 30 for r in quick)
    pasta = client.post("/recipes/discover", json={"search": "spinach"}).json()
    assert [r["title"] for r in pasta] == ["Tomato Spinach Pasta"]


def test_discover_uses_pantry():
    client = make_user()
    client.post("/pantry", json={"name": "Tomato", "quantity": 3})
    pasta = client.post("/recipes/discover", json={"search": "spinach"}).json()[0]
    assert pasta["have_count"] == 1  # "Tomato" matches "Tomatoes"
    assert {"name": "Tomatoes"} not in pasta["missing_ingredients"]


def test_favorites_unique_and_hydrated():
    client = make_user()
    rid = client.post("/recipes/discover", json={}).json()[0]["id"]
    assert client.post(f"/favorites/{rid}").status_code == 201
    assert client.post(f"/favorites/{rid}").status_code == 201  # no duplicate created
    favs = client.get("/favorites").json()
    assert len(favs) == 1 and favs[0]["title"]
    assert client.delete(f"/favorites/{rid}").status_code == 204
    assert client.get("/favorites").json() == []
    assert client.post("/favorites/99999").status_code == 404


# ---------- Shopping ----------

def test_shopping_list():
    alice, bob = make_user(), make_user("b@test.com", "Bob")
    item = alice.post("/shopping-list", json={"name": "Garlic"}).json()
    assert item["quantity"] == 1 and item["is_checked"] is False
    assert alice.patch(f"/shopping-list/{item['id']}", json={"is_checked": True}).json()["is_checked"] is True
    assert bob.patch(f"/shopping-list/{item['id']}", json={"is_checked": False}).status_code == 404
    assert bob.delete(f"/shopping-list/{item['id']}").status_code == 404
    assert alice.delete(f"/shopping-list/{item['id']}").status_code == 204


# ---------- Community ----------

def test_drafts_are_private_until_published():
    alice, bob = make_user(), make_user("b@test.com", "Bob")
    draft = alice.post("/community/recipes", json={"title": "Secret Soup", "ingredients": [{"name": "Water"}]}).json()
    assert draft["is_published"] is False
    feed_titles = lambda c: [r["title"] for r in c.get("/community/recipes").json()]
    assert "Secret Soup" not in feed_titles(bob)
    assert bob.get(f"/recipes/{draft['id']}").status_code == 404
    assert bob.get("/community/recipes/mine").json() == []
    assert [r["title"] for r in alice.get("/community/recipes/mine").json()] == ["Secret Soup"]

    assert bob.patch(f"/community/recipes/{draft['id']}", json={"title": "Hacked"}).status_code == 404
    assert bob.post(f"/community/recipes/{draft['id']}/publish", json={"is_published": True}).status_code == 404
    assert bob.delete(f"/community/recipes/{draft['id']}").status_code == 404
    assert bob.post(f"/community/recipes/{draft['id']}/like").status_code == 404

    alice.post(f"/community/recipes/{draft['id']}/publish", json={"is_published": True})
    assert "Secret Soup" in feed_titles(bob)
    assert bob.get(f"/recipes/{draft['id']}").status_code == 200


def test_likes_once_per_user():
    alice, bob = make_user(), make_user("b@test.com", "Bob")
    post = alice.post("/community/recipes", json={"title": "Toast"}).json()
    alice.post(f"/community/recipes/{post['id']}/publish", json={"is_published": True})
    bob.post(f"/community/recipes/{post['id']}/like")
    r = bob.post(f"/community/recipes/{post['id']}/like").json()
    assert r["like_count"] == 1 and r["liked_by_me"] is True
    r = bob.delete(f"/community/recipes/{post['id']}/like").json()
    assert r["like_count"] == 0 and r["liked_by_me"] is False


def test_comments():
    alice, bob = make_user(), make_user("b@test.com", "Bob")
    post = alice.post("/community/recipes", json={"title": "Toast"}).json()
    alice.post(f"/community/recipes/{post['id']}/publish", json={"is_published": True})
    comment = bob.post(f"/community/recipes/{post['id']}/comments", json={"body": "Nice!"}).json()
    assert comment["author_name"] == "Bob"
    assert bob.post(f"/community/recipes/{post['id']}/comments", json={"body": ""}).status_code == 422
    assert alice.delete(f"/comments/{comment['id']}").status_code == 404  # not Alice's comment
    assert bob.delete(f"/comments/{comment['id']}").status_code == 204


def test_delete_recipe_removes_likes_comments_favorites():
    alice, bob = make_user(), make_user("b@test.com", "Bob")
    post = alice.post("/community/recipes", json={"title": "Toast"}).json()
    alice.post(f"/community/recipes/{post['id']}/publish", json={"is_published": True})
    bob.post(f"/community/recipes/{post['id']}/like")
    bob.post(f"/community/recipes/{post['id']}/comments", json={"body": "Yum"})
    bob.post(f"/favorites/{post['id']}")
    assert alice.delete(f"/community/recipes/{post['id']}").status_code == 204
    assert bob.get("/favorites").json() == []


def test_seeded_demo_account_works():
    client = TestClient(app)
    r = client.post("/auth/login", json={"email": "demo@cookingnexus.local", "password": "demo-password"})
    assert r.status_code == 200
    assert len(client.get("/pantry").json()) == 7
    assert len(client.get("/community/recipes").json()) == 3
