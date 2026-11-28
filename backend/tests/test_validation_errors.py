from fastapi.testclient import TestClient
from app.main import app


def test_validation_error_does_not_echo_password():
    with TestClient(app) as client:
        password = "abc"

        response = client.post(
            "/auth/register",
            json={
                "email": "validation@example.com",
                "display_name": "Validation Test",
                "password": password
            }
        )

        assert response.status_code == 422

        for error in response.json()["detail"]:
            assert "input" not in error
            assert "ctx" not in error

def test_non_finite_quantities():
    with TestClient(app, raise_server_exceptions=False) as client:
        credentials = {
            "email": "quantity-test@example.com",
            "password": "TestPassword123"
        }

        response = client.post(
            "/auth/register",
            json={
                **credentials,
                "display_name": "Quantity Test"
            }
        )
        assert response.status_code == 201

        response = client.post(
            "/auth/login",
            json=credentials
        )
        assert response.status_code == 200

        for endpoint in ["/pantry", "/shopping-list"]:
            before = client.get(endpoint)
            assert before.status_code == 200

            for value in ["Infinity", "-Infinity", "NaN", "1e999"]:
                response = client.post(
                    endpoint,
                    content=(
                        '{"name":"Test Item","quantity":'
                        + value + '}'
                    ),
                    headers={"Content-Type": "application/json"}
                )

                assert response.status_code == 422, (
                    endpoint, value, response.status_code
                )

            after = client.get(endpoint)
            assert after.status_code == 200
            assert before.json() == after.json()