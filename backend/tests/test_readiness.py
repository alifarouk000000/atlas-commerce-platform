import pytest
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


@pytest.fixture(autouse=True)
def no_dependencies(monkeypatch):
    for name in ("DATABASE_URL", "REDIS_URL", "RABBITMQ_URL"):
        monkeypatch.delenv(name, raising=False)


@pytest.mark.parametrize(
    ("variable", "url", "name", "code", "status"),
    [
        (
            "DATABASE_URL",
            "postgresql://u:secret@127.0.0.1:1/db",
            "database",
            503,
            "not ready",
        ),
        ("REDIS_URL", "redis://:secret@127.0.0.1:1/0", "redis", 200, "degraded"),
        ("RABBITMQ_URL", "amqp://u:secret@127.0.0.1:1/", "rabbitmq", 200, "degraded"),
    ],
)
def test_reports_a_dependency_that_is_down(monkeypatch, variable, url, name, code, status):
    monkeypatch.setenv(variable, url)
    response = client.get("/health/ready")
    assert response.status_code == code
    assert response.json() == {"status": status, "dependencies": {name: "unavailable"}}
    assert "secret" not in response.text


def test_orders_need_a_database():
    assert client.get("/orders").status_code == 503


@pytest.mark.parametrize("order", [{"item": "", "quantity": 1}, {"item": "pen", "quantity": 0}])
def test_invalid_orders_are_rejected(monkeypatch, order):
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@127.0.0.1:1/db")
    assert client.post("/orders", json=order).status_code == 422
