from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_live():
    response = client.get("/health/live")
    assert response.status_code == 200
    assert response.json() == {"status": "alive"}


def test_ready():
    response = client.get("/health/ready")
    assert response.status_code == 200


def test_version_comes_from_env(monkeypatch):
    monkeypatch.setenv("APP_VERSION", "1.2.3")
    assert client.get("/version").json() == {"version": "1.2.3"}
