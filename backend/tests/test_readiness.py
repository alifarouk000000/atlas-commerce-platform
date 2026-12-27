import pytest
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


@pytest.mark.parametrize(
    ("variable", "url", "name"),
    [
        ("DATABASE_URL", "postgresql://user:secret@127.0.0.1:1/db", "database"),
        ("REDIS_URL", "redis://:secret@127.0.0.1:1/0", "redis"),
        ("RABBITMQ_URL", "amqp://user:secret@127.0.0.1:1/", "rabbitmq"),
    ],
)
def test_not_ready_when_dependency_is_down(monkeypatch, variable, url, name):
    for other in ("DATABASE_URL", "REDIS_URL", "RABBITMQ_URL"):
        monkeypatch.delenv(other, raising=False)
    monkeypatch.setenv(variable, url)
    response = client.get("/health/ready")
    assert response.status_code == 503
    assert response.json()["dependencies"] == {name: "unavailable"}
    assert "secret" not in response.text
