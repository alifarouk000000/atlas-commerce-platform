import json
import logging
import os

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.dependencies import connect_database, connect_rabbitmq, connect_redis

CACHE_KEY = "orders:latest"
CACHE_SECONDS = 30
QUEUE = "orders.created"
TABLE = """
CREATE TABLE IF NOT EXISTS orders (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    item text NOT NULL,
    quantity integer NOT NULL CHECK (quantity > 0),
    created_at timestamptz NOT NULL DEFAULT now()
)
"""

logger = logging.getLogger("atlas")


def require_database():
    if not os.getenv("DATABASE_URL"):
        raise HTTPException(503, "Orders need a database")


router = APIRouter(prefix="/orders", dependencies=[Depends(require_database)])


class NewOrder(BaseModel):
    item: str = Field(min_length=1, max_length=100)
    quantity: int = Field(ge=1, le=1000)


def log_problem(event: str):
    # The error itself can contain a connection URL, so log only what failed
    logger.warning(json.dumps({"level": "warning", "service": "atlas-backend", "event": event}))


def use_cache(action):
    """Redis only makes reads faster, so a failure must not fail the request."""
    if not os.getenv("REDIS_URL"):
        return None
    try:
        with connect_redis() as client:
            return action(client)
    except Exception:
        log_problem("cache unavailable")
        return None


def publish(order: dict):
    if not os.getenv("RABBITMQ_URL"):
        return
    try:
        connection = connect_rabbitmq()
        channel = connection.channel()
        channel.queue_declare(queue=QUEUE, durable=True, arguments={"x-max-length": 10000})
        channel.basic_publish(exchange="", routing_key=QUEUE, body=json.dumps(order))
        connection.close()
    except Exception:
        log_problem("order event not published")


@router.post("", status_code=201)
def create_order(order: NewOrder):
    with connect_database() as connection:
        connection.execute(TABLE)
        row = connection.execute(
            "INSERT INTO orders (item, quantity) VALUES (%s, %s) RETURNING id",
            (order.item, order.quantity),
        ).fetchone()
    created = {"id": row[0], **order.model_dump()}
    use_cache(lambda client: client.delete(CACHE_KEY))
    publish(created)
    return created


@router.get("")
def list_orders():
    cached = use_cache(lambda client: client.get(CACHE_KEY))
    if cached:
        return json.loads(cached)
    with connect_database() as connection:
        connection.execute(TABLE)
        rows = connection.execute(
            "SELECT id, item, quantity FROM orders ORDER BY id DESC LIMIT 20"
        ).fetchall()
    orders = [{"id": r[0], "item": r[1], "quantity": r[2]} for r in rows]
    use_cache(lambda client: client.set(CACHE_KEY, json.dumps(orders), ex=CACHE_SECONDS))
    return orders
