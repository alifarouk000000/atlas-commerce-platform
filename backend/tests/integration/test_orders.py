import json
import os
import uuid

import pytest
from fastapi.testclient import TestClient

from app.dependencies import connect_rabbitmq, connect_redis
from app.main import app
from app.orders import CACHE_KEY, QUEUE

client = TestClient(app)

pytestmark = pytest.mark.skipif(
    not all(os.getenv(name) for name in ("DATABASE_URL", "REDIS_URL", "RABBITMQ_URL")),
    reason="needs DATABASE_URL, REDIS_URL and RABBITMQ_URL",
)


def last_event():
    connection = connect_rabbitmq()
    channel = connection.channel()
    event = None
    while (message := channel.basic_get(QUEUE, auto_ack=True))[2] is not None:
        event = json.loads(message[2])
    connection.close()
    return event


def test_order_is_stored_cached_and_published():
    item = f"keyboard-{uuid.uuid4()}"
    created = client.post("/orders", json={"item": item, "quantity": 2})
    assert created.status_code == 201
    assert last_event() == created.json()

    assert client.get("/orders").json()[0] == created.json()
    with connect_redis() as redis:
        assert json.loads(redis.get(CACHE_KEY))[0]["item"] == item


def test_a_new_order_clears_the_cache():
    client.get("/orders")
    created = client.post("/orders", json={"item": "mouse", "quantity": 1}).json()
    assert client.get("/orders").json()[0] == created


def test_orders_work_without_cache_and_broker(monkeypatch):
    monkeypatch.setenv("REDIS_URL", "redis://127.0.0.1:1/0")
    monkeypatch.setenv("RABBITMQ_URL", "amqp://guest:guest@127.0.0.1:1/")
    created = client.post("/orders", json={"item": "cable", "quantity": 3})
    assert created.status_code == 201
    assert client.get("/orders").json()[0] == created.json()
