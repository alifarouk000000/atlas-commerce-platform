"""Start PostgreSQL, Redis and RabbitMQ, and give the dev backend access to them."""

import base64
import json
import secrets
import subprocess
import sys

NS = "atlas-data"
APP_NS = "atlas-dev"
SERVICES = ("postgres", "redis", "rabbitmq")


def kubectl(*args, stdin=None):
    result = subprocess.run(["kubectl", *args], capture_output=True, text=True, input=stdin)
    if result.returncode != 0:
        sys.exit(f"kubectl {' '.join(args[:4])} failed: {result.stderr.strip()[-800:]}")
    return result.stdout.strip()


def save_secret(namespace, name, values):
    manifest = {
        "apiVersion": "v1",
        "kind": "Secret",
        "metadata": {"name": name, "namespace": namespace},
        "stringData": values,
    }
    # Server-side apply does not copy the values into an annotation
    kubectl("apply", "--server-side", "--force-conflicts", "-f", "-", stdin=json.dumps(manifest))


def get_password(name):
    encoded = kubectl(
        "get", "secret", name, "-n", NS, "--ignore-not-found", "-o", "jsonpath={.data.password}"
    )
    if encoded:
        return base64.b64decode(encoded).decode()
    password = secrets.token_urlsafe(32)
    save_secret(NS, name, {"password": password})
    return password


def main():
    kubectl("apply", "-f", "deploy/database/postgres.yaml")
    passwords = {name: get_password(name) for name in SERVICES}
    kubectl("apply", "-f", "deploy/database/cache-and-broker.yaml")
    for workload in ("statefulset/postgres", "deployment/redis", "statefulset/rabbitmq"):
        print(f"Waiting for {workload}", flush=True)
        kubectl("rollout", "status", workload, "-n", NS, "--timeout=360s")

    host = f"{NS}.svc"
    save_secret(
        APP_NS,
        "atlas-backend",
        {
            "DATABASE_URL": f"postgresql://atlas:{passwords['postgres']}@postgres.{host}:5432/atlas",
            "REDIS_URL": f"redis://:{passwords['redis']}@redis.{host}:6379/0",
            "RABBITMQ_URL": f"amqp://atlas:{passwords['rabbitmq']}@rabbitmq.{host}:5672/",
        },
    )
    print("[PASS] data services are running and atlas-dev can use them")


if __name__ == "__main__":
    main()
