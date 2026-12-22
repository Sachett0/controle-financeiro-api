import os

# Precisa vir antes de importar app: as configurações são lidas na importação.
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL", "sqlite://")
os.environ["JWT_SECRET"] = "segredo-usado-somente-nos-testes-0123456789"

from collections.abc import Callable, Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.database import Base, get_session
from app.main import app

URL = os.environ["DATABASE_URL"]

if URL.startswith("sqlite"):
    engine = create_engine(URL, connect_args={"check_same_thread": False}, poolclass=StaticPool)

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection, _record):
        connection.execute("PRAGMA foreign_keys=ON")
else:
    engine = create_engine(URL)


@pytest.fixture
def client() -> Iterator[TestClient]:
    def override() -> Iterator[Session]:
        with Session(engine, expire_on_commit=False) as session:
            yield session

    Base.metadata.create_all(engine)
    app.dependency_overrides[get_session] = override
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(engine)


@pytest.fixture
def login(client: TestClient) -> Callable[[str], dict[str, str]]:
    """Cadastra um usuário e devolve o cabeçalho de autenticação dele."""

    def _login(email: str) -> dict[str, str]:
        password = "senha-de-teste"
        response = client.post("/auth/register", json={"email": email, "password": password})
        assert response.status_code == 201, response.text
        response = client.post("/auth/login", data={"username": email, "password": password})
        assert response.status_code == 200, response.text
        return {"Authorization": f"Bearer {response.json()['access_token']}"}

    return _login


@pytest.fixture
def user(client: TestClient, login) -> TestClient:
    """Cliente já autenticado."""
    client.headers.update(login("ana@example.com"))
    return client
