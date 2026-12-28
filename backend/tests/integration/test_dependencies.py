import os
import uuid

import pika
import psycopg
import pytest
import redis
from fastapi.testclient import TestClient

from app.main import app

URLS = ("DATABASE_URL", "REDIS_URL", "RABBITMQ_URL")

pytestmark = pytest.mark.skipif(
    not all(os.getenv(name) for name in URLS),
    reason="needs DATABASE_URL, REDIS_URL and RABBITMQ_URL",
)


def test_database_stores_and_reads_rows():
    with psycopg.connect(os.environ["DATABASE_URL"]) as connection:
        connection.execute("CREATE TEMP TABLE items (name text)")
        connection.execute("INSERT INTO items VALUES (%s)", ("keyboard",))
        row = connection.execute("SELECT name FROM items").fetchone()
    assert row == ("keyboard",)


def test_redis_stores_and_reads_values():
    key = f"test:{uuid.uuid4()}"
    with redis.Redis.from_url(os.environ["REDIS_URL"]) as client:
        client.set(key, "cached", ex=30)
        assert client.get(key) == b"cached"
        client.delete(key)


def test_rabbitmq_delivers_messages():
    connection = pika.BlockingConnection(pika.URLParameters(os.environ["RABBITMQ_URL"]))
    channel = connection.channel()
    queue = channel.queue_declare(queue="", exclusive=True).method.queue
    channel.basic_publish(exchange="", routing_key=queue, body=b"order created")
    _, _, body = next(channel.consume(queue, auto_ack=True, inactivity_timeout=5))
    connection.close()
    assert body == b"order created"


def test_ready_reports_all_dependencies():
    response = TestClient(app).get("/health/ready")
    assert response.status_code == 200
    assert response.json()["dependencies"] == {
        "database": "ok",
        "redis": "ok",
        "rabbitmq": "ok",
    }
