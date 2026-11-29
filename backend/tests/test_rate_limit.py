import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app import config
from app.database import Base, engine, SessionLocal
from app.main import app
from app.models import LoginRateLimit
from app import rate_limit


@pytest.fixture(autouse=True)
def fresh_db():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)

    yield


def login(client, email, password="wrong-password"):
    return client.post(
        "/auth/login",
        json={
            "email": email,
            "password": password
        }
    )


def register(client, email="chef@test.com"):
    response = client.post(
        "/auth/register",
        json={
            "email": email,
            "password": "password123",
            "display_name": "Chef"
        }
    )

    assert response.status_code == 201


def test_normal_login_still_works():
    client = TestClient(app)

    register(client)

    response = login(
        client,
        "chef@test.com",
        "password123"
    )

    assert response.status_code == 200
    assert client.get("/me").status_code == 200

def test_repeated_failed_attempts_are_limited():
    client = TestClient(app)

    register(client)

    for _ in range(config.LOGIN_RATE_EMAIL_LIMIT):
        response = login(
            client,
            "chef@test.com"
        )

        assert response.status_code == 401

    response = login(
        client,
        "chef@test.com"
    )

    assert response.status_code == 429
    assert int(response.headers["Retry-After"]) > 0

def test_unknown_account_is_also_limited():
    client = TestClient(app)

    for _ in range(config.LOGIN_RATE_EMAIL_LIMIT):
        assert login(
            client,
            "unknown@test.com"
        ).status_code == 401

    assert login(
        client,
        "unknown@test.com"
    ).status_code == 429

def test_email_limit_is_case_insensitive():
    client = TestClient(app)

    for _ in range(config.LOGIN_RATE_EMAIL_LIMIT):
        assert login(
            client,
            "CHEF@TEST.COM"
        ).status_code == 401

    assert login(
        client,
        "chef@test.com"
    ).status_code == 429

def test_ip_limit_blocks_multiple_accounts(monkeypatch):
    monkeypatch.setattr(
        config,
        "LOGIN_RATE_IP_LIMIT",
        3
    )

    client = TestClient(app)

    for i in range(3):
        assert login(
            client,
            f"user{i}@test.com"
        ).status_code == 401

    assert login(
        client,
        "another@test.com"
    ).status_code == 429

def test_rate_limit_expires(monkeypatch):
    clock = [1800]

    monkeypatch.setattr(
        rate_limit,
        "time",
        type(
            "Clock",
            (),
            {"time": staticmethod(lambda: clock[0])}
        )
    )

    client = TestClient(app)

    for _ in range(config.LOGIN_RATE_EMAIL_LIMIT):
        assert login(
            client,
            "chef@test.com"
        ).status_code == 401

    assert login(
        client,
        "chef@test.com"
    ).status_code == 429

    clock[0] += config.LOGIN_RATE_WINDOW_SECONDS

    assert login(
        client,
        "chef@test.com"
    ).status_code == 401

def test_email_limit_does_not_block_other_accounts():
    client = TestClient(app)

    for _ in range(config.LOGIN_RATE_EMAIL_LIMIT):
        login(client, "first@test.com")

    assert login(
        client,
        "first@test.com"
    ).status_code == 429

    assert login(
        client,
        "second@test.com"
    ).status_code == 401

def test_rate_limit_persists_between_clients():
    first = TestClient(app)
    second = TestClient(app)

    for _ in range(config.LOGIN_RATE_EMAIL_LIMIT):
        login(first, "chef@test.com")

    assert login(
        second,
        "chef@test.com"
    ).status_code == 429

def test_rate_limit_keys_do_not_store_raw_identifiers():
    client = TestClient(app)

    login(client, "private@test.com")

    with SessionLocal() as db:
        records = db.scalars(
            select(LoginRateLimit)
        ).all()

        assert len(records) == 2

        for record in records:
            assert len(record.key) == 64
            assert "private@test.com" not in record.key
            assert "testclient" not in record.key
            assert record.attempts == 1