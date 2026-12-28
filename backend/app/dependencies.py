import os
from concurrent.futures import ThreadPoolExecutor

import pika
import psycopg
import redis

TIMEOUT_SECONDS = 2


def connect_database():
    return psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=TIMEOUT_SECONDS)


def connect_redis():
    return redis.Redis.from_url(
        os.environ["REDIS_URL"],
        socket_connect_timeout=TIMEOUT_SECONDS,
        socket_timeout=TIMEOUT_SECONDS,
    )


def connect_rabbitmq():
    parameters = pika.URLParameters(os.environ["RABBITMQ_URL"])
    parameters.socket_timeout = TIMEOUT_SECONDS
    parameters.blocked_connection_timeout = TIMEOUT_SECONDS
    return pika.BlockingConnection(parameters)


def check_database():
    with connect_database() as connection:
        connection.execute("SELECT 1")


def check_redis():
    with connect_redis() as client:
        client.ping()


def check_rabbitmq():
    connect_rabbitmq().close()


CHECKS = {
    "database": ("DATABASE_URL", check_database),
    "redis": ("REDIS_URL", check_redis),
    "rabbitmq": ("RABBITMQ_URL", check_rabbitmq),
}


def run_check(check) -> str:
    try:
        check()
        return "ok"
    except Exception:
        # Never return the error text: it can contain the connection URL
        return "unavailable"


def check_dependencies() -> dict[str, str]:
    """Check each dependency that has a URL configured, all at the same time."""
    configured = {name: check for name, (variable, check) in CHECKS.items() if os.getenv(variable)}
    with ThreadPoolExecutor(max_workers=len(CHECKS)) as pool:
        return dict(zip(configured, pool.map(run_check, configured.values()), strict=True))
