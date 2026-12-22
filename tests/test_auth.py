from datetime import UTC, datetime, timedelta

import jwt
import pytest

from app.config import get_settings


def test_register_never_returns_password(client):
    response = client.post(
        "/auth/register", json={"email": "Ana@Example.com", "password": "senha-de-teste"}
    )
    assert response.status_code == 201
    assert response.json() == {"id": response.json()["id"], "email": "ana@example.com"}


def test_duplicate_email_ignores_case(client, login):
    login("ana@example.com")
    response = client.post(
        "/auth/register", json={"email": "ANA@example.com", "password": "outra-senha"}
    )
    assert response.status_code == 409


def test_short_password_is_rejected(client):
    response = client.post("/auth/register", json={"email": "a@example.com", "password": "123"})
    assert response.status_code == 422


@pytest.mark.parametrize("email", ["ana@example.com", "ninguem@example.com"])
def test_login_failure_does_not_reveal_whether_email_exists(client, login, email):
    login("ana@example.com")
    response = client.post("/auth/login", data={"username": email, "password": "errada"})
    assert response.status_code == 401
    assert response.json()["detail"] == "E-mail ou senha incorretos"


def test_me_returns_logged_user(user):
    assert user.get("/auth/me").json()["email"] == "ana@example.com"


@pytest.mark.parametrize("path", ["/accounts", "/categories", "/transactions", "/auth/me"])
def test_routes_require_token(client, path):
    assert client.get(path).status_code == 401


def test_expired_and_forged_tokens_are_rejected(user):
    user_id = str(user.get("/auth/me").json()["id"])
    secret = get_settings().jwt_secret.get_secret_value()
    past, future = (datetime.now(UTC) + timedelta(hours=h) for h in (-1, 1))
    expired = jwt.encode({"sub": user_id, "exp": past}, secret, algorithm="HS256")
    forged = jwt.encode({"sub": user_id, "exp": future}, "x" * 40, algorithm="HS256")
    for token in (expired, forged, "lixo"):
        response = user.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert response.status_code == 401
