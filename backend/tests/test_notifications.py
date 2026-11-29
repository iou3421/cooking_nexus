"""API regression tests for community notifications and recipient isolation."""
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.database import Base, engine
from app.main import app
from app.models import Notification


@pytest.fixture(autouse=True)
def fresh_db():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield


def user(name):
    client = TestClient(app)
    credentials = {"email": f"{name}@example.com", "password": "password123"}
    assert client.post("/auth/register", json={**credentials, "display_name": name}).status_code == 201
    assert client.post("/auth/login", json=credentials).status_code == 200
    return client


def recipe(owner, published=True):
    response = owner.post("/community/recipes", json={"title": "Toast"})
    assert response.status_code == 201
    rid = response.json()["id"]
    if published:
        assert owner.post(f"/community/recipes/{rid}/publish", json={"is_published": True}).status_code == 200
    return rid


def notifications(client):
    response = client.get("/notifications")
    assert response.status_code == 200
    return response.json()


def like(client, rid):
    assert client.post(f"/community/recipes/{rid}/like").status_code == 200


def comment(client, rid):
    assert client.post(f"/community/recipes/{rid}/comments", json={"body": "Nice!"}).status_code == 201


@pytest.mark.parametrize("method,path", [("GET", "/notifications"), ("PATCH", "/notifications/read-all"), ("PATCH", "/notifications/1/read")])
def test_authentication_required(method, path):
    assert TestClient(app).request(method, path).status_code == 401


def test_like_and_comment_payload_and_order():
    owner, actor = user("Alice"), user("Bob")
    rid = recipe(owner)
    like(actor, rid)
    comment(actor, rid)
    items = notifications(owner)
    assert [item["type"] for item in items] == ["comment", "like"]
    for item in items:
        assert item["actor"] == {"id": actor.get("/me").json()["id"], "display_name": "Bob"}
        assert item["recipe"] == {"id": rid, "title": "Toast"}
        assert item["is_read"] is False
        assert datetime.fromisoformat(item["created_at"])
    assert notifications(actor) == []


def test_duplicate_like_and_self_interactions():
    owner, actor = user("Alice"), user("Bob")
    rid = recipe(owner)
    like(owner, rid)
    comment(owner, rid)
    assert notifications(owner) == []
    like(actor, rid)
    like(actor, rid)
    assert [item["type"] for item in notifications(owner)] == ["like"]


def test_single_read_is_idempotent_and_private():
    owner, actor = user("Alice"), user("Bob")
    rid = recipe(owner)
    like(actor, rid)
    comment(actor, rid)
    first, second = notifications(owner)
    path = f"/notifications/{first['id']}/read"
    assert actor.patch(path).status_code == 404
    assert notifications(owner)[0]["is_read"] is False
    assert owner.patch("/notifications/999999/read").status_code == 404
    for _ in range(2):
        response = owner.patch(path)
        assert response.status_code == 200 and response.json() == {"ok": True}
    assert {item["id"]: item["is_read"] for item in notifications(owner)} == {first["id"]: True, second["id"]: False}


def test_read_all_only_affects_current_recipient():
    alice, bob = user("Alice"), user("Bob")
    rid = recipe(alice)
    like(bob, rid)
    comment(bob, rid)
    like(alice, recipe(bob))
    for _ in range(2):
        response = alice.patch("/notifications/read-all")
        assert response.status_code == 200 and response.json() == {"ok": True}
    assert len(notifications(alice)) == 2
    assert all(item["is_read"] for item in notifications(alice))
    assert len(notifications(bob)) == 1
    assert notifications(bob)[0]["is_read"] is False
    comment(bob, rid)
    assert notifications(alice)[0]["is_read"] is False


def test_failed_interactions_do_not_notify():
    owner, actor = user("Alice"), user("Bob")
    draft = recipe(owner, published=False)
    assert actor.post(f"/community/recipes/{draft}/like").status_code == 404
    assert actor.post(f"/community/recipes/{draft}/comments", json={"body": "Nice!"}).status_code == 404
    rid = recipe(owner)
    assert actor.post(f"/community/recipes/{rid}/comments", json={"body": ""}).status_code == 422
    assert notifications(owner) == []


def test_list_limit_and_deterministic_order():
    owner, actor = user("Alice"), user("Bob")
    rid = recipe(owner)
    owner_id = owner.get("/me").json()["id"]
    actor_id = actor.get("/me").json()["id"]
    with Session(engine) as db:
        for i in range(55):
            db.add(Notification(recipient_user_id=owner_id, actor_user_id=actor_id,
                                recipe_id=rid, notification_type="comment",
                                created_at=datetime(2026, 1, 1) + timedelta(seconds=i // 2)))
        db.commit()
    items = notifications(owner)
    assert len(items) == 50
    assert [item["id"] for item in items] == list(range(55, 5, -1))
    assert owner.patch("/notifications/read-all").status_code == 200
    with Session(engine) as db:
        assert db.query(Notification).filter_by(is_read=False).count() == 0
