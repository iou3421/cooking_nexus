"""Shared test setup: tests never talk to a real model, whatever is in your .env."""
import os

os.environ.setdefault("DATABASE_URL", "sqlite:///./test.db")
os.environ.setdefault("JWT_SECRET", "test-secret-that-is-at-least-32-bytes-long")

import pytest

from app import config


@pytest.fixture(autouse=True)
def model_off_by_default(monkeypatch):
    monkeypatch.setattr(config, "LLM_ENABLED", False)
    monkeypatch.setattr(config, "LLM_URL", "http://127.0.0.1:11434")
    monkeypatch.setattr(config, "LLM_TOP_N", 4)
