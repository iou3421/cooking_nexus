"""Tests for recipe discovery ranking and the local-model adapter.

The real model is never called: tests replace llm_adapter._call_ollama with a fake.
Run with:  pytest
"""
import json
import os
import urllib.error

os.environ["DATABASE_URL"] = "sqlite:///./test.db"
os.environ["JWT_SECRET"] = "test-secret-that-is-at-least-32-bytes-long"

import pytest
from fastapi.testclient import TestClient

from app import config
from app.database import Base, engine
from app.main import app
from app.recipe_intel import llm_adapter
from app.seed import main as seed


@pytest.fixture(autouse=True)
def fresh_db():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    seed()
    yield


def make_user(email="a@test.com", name="Alice", pantry=()):
    client = TestClient(app)
    client.post("/auth/register", json={"email": email, "password": "password123", "display_name": name})
    client.post("/auth/login", json={"email": email, "password": "password123"})
    for item in pantry:
        assert client.post("/pantry", json={"name": item, "quantity": 1}).status_code == 201
    return client


FRIED_RICE_PANTRY = ["Rice", "Carrots", "Peas", "Onions", "Soy Sauce"]


def reply(*pairs):
    """Build what a model would answer: reply((1, 'text'), (2, 'text'))."""
    return json.dumps({"explanations": [{"recipe_id": i, "reason": r} for i, r in pairs]})


# ---------- Ranking (no model involved) ----------

def test_best_pantry_match_comes_first():
    client = make_user(pantry=FRIED_RICE_PANTRY)
    results = client.post("/recipes/discover", json={}).json()
    assert results[0]["title"] == "Vegetable Fried Rice"
    assert results[0]["have_count"] == 5 and results[0]["missing_ingredients"] == []
    shares = [r["have_count"] / len(r["ingredients"]) for r in results]
    assert shares == sorted(shares, reverse=True)


def test_ranking_keeps_dietary_filters():
    client = make_user(pantry=FRIED_RICE_PANTRY)
    results = client.post("/recipes/discover", json={"dietary_tags": ["Vegan"]}).json()
    assert results and all("Vegan" in r["dietary_tags"] for r in results)
    assert all(r["title"] != "Vegetable Fried Rice" for r in results)  # not tagged Vegan in the data


# ---------- parse_reasons: validation of model output ----------

def test_parse_drops_recipe_ids_that_were_not_sent():
    text = reply((1, "good"), (99, "invented recipe"))
    assert llm_adapter.parse_reasons(text, {1, 2}) == {1: "good"}


@pytest.mark.parametrize("raw", ["not json", "[]", "{}", '{"explanations": "x"}', '{"explanations": [1, "a"]}', ""])
def test_parse_rejects_junk(raw):
    assert llm_adapter.parse_reasons(raw, {1, 2}) == {}


def test_parse_cleans_and_limits_reasons():
    long_text = "word " * 100
    text = json.dumps({"explanations": [
        {"recipe_id": 1, "reason": "  spaced \n out  "},
        {"recipe_id": 1, "reason": "duplicate id, ignored"},
        {"recipe_id": 2, "reason": long_text},
        {"recipe_id": "3", "reason": "string id, ignored"},
        {"recipe_id": True, "reason": "bool id, ignored"},
        {"recipe_id": 4, "reason": "   "},
    ]})
    out = llm_adapter.parse_reasons(text, {1, 2, 3, 4})
    assert out[1] == "spaced out"
    assert len(out[2]) <= llm_adapter.MAX_REASON_CHARS
    assert set(out) == {1, 2}


# ---------- explain: failure handling ----------

CANDIDATES = [{"id": 1, "title": "A", "have": ["rice"], "missing": ["soy sauce"]},
              {"id": 2, "title": "B", "have": ["carrots"], "missing": []}]


def test_explain_off_by_default(monkeypatch):
    monkeypatch.setattr(config, "LLM_ENABLED", False)
    monkeypatch.setattr(llm_adapter, "_call_ollama", lambda *a: pytest.fail("model must not be called"))
    assert llm_adapter.explain(CANDIDATES, []) == ({}, "off")


def test_explain_statuses(monkeypatch):
    monkeypatch.setattr(config, "LLM_ENABLED", True)
    monkeypatch.setattr(llm_adapter, "_call_ollama", lambda p, n: reply((1, "a"), (2, "b")))
    assert llm_adapter.explain(CANDIDATES, [])[1] == "ok"
    monkeypatch.setattr(llm_adapter, "_call_ollama", lambda p, n: reply((1, "a")))
    assert llm_adapter.explain(CANDIDATES, [])[1] == "partial"
    monkeypatch.setattr(llm_adapter, "_call_ollama", lambda p, n: reply((99, "invented")))
    assert llm_adapter.explain(CANDIDATES, []) == ({}, "invalid")
    assert llm_adapter.explain([], []) == ({}, "skipped")


@pytest.mark.parametrize("error", [urllib.error.URLError("refused"), TimeoutError(), ConnectionResetError(),
                                   ValueError("bad json"), KeyError("message")])
def test_explain_survives_model_errors(monkeypatch, error):
    monkeypatch.setattr(config, "LLM_ENABLED", True)

    def boom(prompt, count):
        raise error
    monkeypatch.setattr(llm_adapter, "_call_ollama", boom)
    assert llm_adapter.explain(CANDIDATES, []) == ({}, "unavailable")


def test_model_url_must_be_local(monkeypatch):
    monkeypatch.setattr(config, "LLM_ENABLED", True)
    monkeypatch.setattr(config, "LLM_URL", "http://example.com:11434")
    monkeypatch.setattr(llm_adapter, "_call_ollama", lambda *a: pytest.fail("must not call a remote host"))
    assert llm_adapter.explain(CANDIDATES, []) == ({}, "unavailable")


def test_prompt_contains_recipe_facts_only():
    prompt = llm_adapter.build_prompt(CANDIDATES, ["Vegan"])
    assert "1 | A | have: rice | missing: soy sauce" in prompt
    assert "Vegan" in prompt
    assert "@" not in prompt  # no emails or other account data


# ---------- The route with a fake model ----------

def test_route_adds_reasons_but_never_changes_order(monkeypatch):
    client = make_user(pantry=FRIED_RICE_PANTRY + ["Tomatoes", "Spinach"])
    baseline = client.post("/recipes/discover", json={})
    assert baseline.headers["X-AI-Status"] == "off"
    base_ids = [r["id"] for r in baseline.json()]
    assert not any("reason" in r for r in baseline.json())

    monkeypatch.setattr(config, "LLM_ENABLED", True)
    seen = {}

    def fake(prompt, count):
        seen["prompt"] = prompt
        # A model that tries to reorder, and invents recipe 999.
        return reply((base_ids[2], "third in the list"), (999, "made up"), (base_ids[0], "first in the list"))
    monkeypatch.setattr(llm_adapter, "_call_ollama", fake)

    r = client.post("/recipes/discover", json={})
    assert r.status_code == 200
    assert r.headers["X-AI-Status"] == "partial"
    body = r.json()
    assert [x["id"] for x in body] == base_ids                      # order set by the backend only
    assert {x["id"]: x["reason"] for x in body if "reason" in x} == {
        base_ids[0]: "first in the list", base_ids[2]: "third in the list"}
    assert "a@test.com" not in seen["prompt"] and "Alice" not in seen["prompt"]


def test_route_still_works_when_model_is_down(monkeypatch):
    client = make_user(pantry=FRIED_RICE_PANTRY)
    monkeypatch.setattr(config, "LLM_ENABLED", True)

    def down(prompt, count):
        raise urllib.error.URLError("connection refused")
    monkeypatch.setattr(llm_adapter, "_call_ollama", down)
    r = client.post("/recipes/discover", json={})
    assert r.status_code == 200 and r.headers["X-AI-Status"] == "unavailable"
    assert r.json()[0]["title"] == "Vegetable Fried Rice"
    assert not any("reason" in x for x in r.json())


def test_empty_pantry_skips_the_model(monkeypatch):
    client = make_user()
    monkeypatch.setattr(config, "LLM_ENABLED", True)
    monkeypatch.setattr(llm_adapter, "_call_ollama", lambda *a: pytest.fail("nothing to explain"))
    r = client.post("/recipes/discover", json={})
    assert r.status_code == 200 and r.headers["X-AI-Status"] == "skipped"


def test_only_top_n_get_explained(monkeypatch):
    client = make_user(pantry=["Rice", "Carrots", "Onions", "Tomatoes", "Spinach", "Garlic"])
    monkeypatch.setattr(config, "LLM_ENABLED", True)
    monkeypatch.setattr(config, "LLM_TOP_N", 2)
    counts = []
    monkeypatch.setattr(llm_adapter, "_call_ollama", lambda p, n: counts.append(n) or reply())
    client.post("/recipes/discover", json={})
    assert counts == [2]
