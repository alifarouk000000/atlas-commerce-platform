from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_metrics_count_requests():
    client.get("/version")
    body = client.get("/metrics").text
    assert 'http_requests_total{method="GET",path="/version",status="200"}' in body


def test_unknown_paths_share_one_label():
    client.get("/no-such-page")
    body = client.get("/metrics").text
    assert 'path="unmatched",status="404"' in body
    assert "no-such-page" not in body


def test_response_has_request_id():
    assert client.get("/version").headers["X-Request-ID"]
