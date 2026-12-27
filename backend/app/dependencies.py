import os

import pika
import psycopg
import redis

TIMEOUT_SECONDS = 2


def check_database(url: str):
    with psycopg.connect(url, connect_timeout=TIMEOUT_SECONDS) as connection:
        connection.execute("SELECT 1")


def check_redis(url: str):
    with redis.Redis.from_url(
        url,
        socket_connect_timeout=TIMEOUT_SECONDS,
        socket_timeout=TIMEOUT_SECONDS,
    ) as client:
        client.ping()


def check_rabbitmq(url: str):
    parameters = pika.URLParameters(url)
    parameters.socket_timeout = TIMEOUT_SECONDS
    parameters.blocked_connection_timeout = TIMEOUT_SECONDS
    pika.BlockingConnection(parameters).close()


CHECKS = {
    "database": ("DATABASE_URL", check_database),
    "redis": ("REDIS_URL", check_redis),
    "rabbitmq": ("RABBITMQ_URL", check_rabbitmq),
}


def check_dependencies() -> dict[str, str]:
    """Check each dependency that has a URL configured."""
    results = {}
    for name, (variable, check) in CHECKS.items():
        url = os.getenv(variable)
        if not url:
            continue
        try:
            check(url)
            results[name] = "ok"
        except Exception:
            # Never return the error text: it can contain the connection URL
            results[name] = "unavailable"
    return results
