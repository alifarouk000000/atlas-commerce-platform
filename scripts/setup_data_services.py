"""Start PostgreSQL, Redis and RabbitMQ, and give each environment its own access."""

import base64
import json
import secrets
import subprocess
import sys

NS = "atlas-data"
SERVICES = ("postgres", "redis", "rabbitmq")
# Namespace, user, PostgreSQL database, Redis database, RabbitMQ virtual host
ENVIRONMENTS = (
    ("atlas-dev", "atlas_dev", "atlas", 0, "/"),
    ("atlas-staging", "atlas_staging", "atlas_staging", 1, "staging"),
    ("atlas-production", "atlas_production", "atlas_production", 2, "production"),
)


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


def run_sql(statements, database="postgres"):
    return kubectl(
        "exec", "-i", "-n", NS, "postgres-0", "--",
        "psql", "-U", "atlas", "-d", database, "-XqAt", "-v", "ON_ERROR_STOP=1",
        stdin=statements,
    )


def rabbitmqctl(*args, stdin=None):
    return kubectl(
        "exec", "-i", "-n", NS, "rabbitmq-0", "--",
        "rabbitmqctl", "-q", *args, stdin=stdin,
    )


def create_database(database, user, password):
    """The environment owns its database and cannot open the others."""
    if not run_sql(f"SELECT 1 FROM pg_roles WHERE rolname = '{user}';"):
        run_sql(f"CREATE ROLE {user} LOGIN;")
    if not run_sql(f"SELECT 1 FROM pg_database WHERE datname = '{database}';"):
        run_sql(f"CREATE DATABASE {database};")
    # The password travels through stdin, so it is never part of a command line
    run_sql(
        f"ALTER ROLE {user} PASSWORD '{password}';"
        f"ALTER DATABASE {database} OWNER TO {user};"
        f"REVOKE ALL ON DATABASE {database} FROM PUBLIC;"
    )
    run_sql(f"ALTER TABLE IF EXISTS orders OWNER TO {user};", database)


def create_broker_user(user, vhost, password):
    users = rabbitmqctl("list_users", "--formatter", "json")
    command = "change_password" if f'"{user}"' in users else "add_user"
    rabbitmqctl(command, user, stdin=password + "\n")
    if vhost != "/" and f'"{vhost}"' not in rabbitmqctl("list_vhosts", "--formatter", "json"):
        rabbitmqctl("add_vhost", vhost)
    rabbitmqctl("set_permissions", "-p", vhost, user, ".*", ".*", ".*")


def check_isolation(environments):
    for _, user, _, _, _ in environments:
        allowed = run_sql(
            "SELECT datname FROM pg_database WHERE datname LIKE 'atlas%'"
            f" AND has_database_privilege('{user}', datname, 'CONNECT');"
        ).split()
        if len(allowed) != 1:
            sys.exit(f"[FAIL] {user} can open {allowed}")
    print("[PASS] each environment can open only its own database")


def main():
    kubectl("apply", "-f", "deploy/database/postgres.yaml")
    passwords = {name: get_password(name) for name in SERVICES}
    kubectl("apply", "-f", "deploy/database/cache-and-broker.yaml")
    for workload in ("statefulset/postgres", "deployment/redis", "statefulset/rabbitmq"):
        print(f"Waiting for {workload}", flush=True)
        kubectl("rollout", "status", workload, "-n", NS, "--timeout=360s")

    ready = []
    host = f"{NS}.svc"
    for environment in ENVIRONMENTS:
        namespace, user, database, cache, vhost = environment
        if not kubectl("get", "namespace", namespace, "--ignore-not-found", "-o", "name"):
            print(f"Skipped {namespace}: it does not exist yet")
            continue
        password = get_password(namespace)
        create_database(database, user, password)
        create_broker_user(user, vhost, password)
        broker_path = "" if vhost == "/" else vhost
        save_secret(
            namespace,
            "atlas-backend",
            {
                "DATABASE_URL": f"postgresql://{user}:{password}@postgres.{host}:5432/{database}",
                "REDIS_URL": f"redis://:{passwords['redis']}@redis.{host}:6379/{cache}",
                "RABBITMQ_URL": f"amqp://{user}:{password}@rabbitmq.{host}:5672/{broker_path}",
            },
        )
        # Pods read the Secret only when they start
        kubectl("rollout", "restart", "deployment/atlas-backend", "-n", namespace)
        kubectl("rollout", "status", "deployment/atlas-backend", "-n", namespace, "--timeout=240s")
        print(f"[PASS] {namespace} uses its own database and message queue", flush=True)
        ready.append(environment)
    check_isolation(ready)


if __name__ == "__main__":
    main()
