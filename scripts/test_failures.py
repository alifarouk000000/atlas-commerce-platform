"""Place an order end to end in dev, then break things and prove dev recovers.

Everything this script stops is started again, even when a test fails.
"""

import json
import subprocess
import sys
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path

APP = "atlas-dev"
DATA = "atlas-data"
PROXY = f"/api/v1/namespaces/{APP}/services/atlas-backend:http/proxy"
BACKEND = "app.kubernetes.io/name=atlas-backend"
results = []


def kubectl(*args, check=True, stdin=None):
    result = subprocess.run(["kubectl", *args], capture_output=True, text=True, input=stdin)
    if check and result.returncode != 0:
        raise RuntimeError(f"kubectl {' '.join(args[:4])}: {result.stderr.strip()[-400:]}")
    return result.stdout.strip()


def readiness():
    """The health report, or None when no pod is ready."""
    try:
        return json.loads(kubectl("get", "--raw", f"{PROXY}/health/ready"))
    except (RuntimeError, ValueError):
        return None


def wait_until(condition, problem, timeout=180):
    start = time.monotonic()
    while time.monotonic() - start < timeout:
        if condition():
            return round(time.monotonic() - start, 1)
        time.sleep(1)
    raise RuntimeError(f"{problem} after {timeout}s")


def is_ready():
    report = readiness()
    return report is not None and report["status"] == "ready"


def through_website(path, body=None):
    """Call the API the way a browser does: website, then backend."""
    command = ["wget", "-qO-", "--header", "Content-Type: application/json"]
    if body:
        command += ["--post-data", json.dumps(body)]
    url = f"http://127.0.0.1:8080/api{path}"
    output = kubectl("exec", "-n", APP, "deployment/atlas-frontend", "--", *command, url)
    return json.loads(output)


def queued():
    output = kubectl(
        "exec", "-n", DATA, "rabbitmq-0", "--",
        "rabbitmqctl", "-q", "list_queues", "name", "messages", "--formatter", "json",
    )
    queues = {queue["name"]: queue["messages"] for queue in json.loads(output or "[]")}
    return queues.get("orders.created", 0)


def receiving_traffic():
    """How many pods the service sends requests to."""
    label = "kubernetes.io/service-name=atlas-backend"
    slices = json.loads(kubectl("get", "endpointslices", "-n", APP, "-l", label, "-o", "json"))
    endpoints = [e for item in slices["items"] for e in item.get("endpoints") or []]
    return sum(1 for e in endpoints if e["conditions"].get("ready"))


def pod():
    pods = json.loads(kubectl("get", "pods", "-n", APP, "-l", BACKEND, "-o", "json"))["items"]
    return next(p for p in pods if not p["metadata"].get("deletionTimestamp"))


def restarts():
    return pod()["status"]["containerStatuses"][0]["restartCount"]


def order_reaches_every_service():
    waiting = queued()
    order = through_website("/orders", {"item": f"test-{uuid.uuid4().hex[:8]}", "quantity": 2})
    query = f"SELECT item FROM orders WHERE id = {int(order['id'])}"
    stored = kubectl("exec", "-n", DATA, "postgres-0", "--", "psql", "-U", "atlas", "-qtAc", query)
    if stored != order["item"]:
        raise RuntimeError("the order is not in PostgreSQL")
    if through_website("/orders")[0] != order:
        raise RuntimeError("the order is not in the list")
    cached = kubectl(
        "exec", "-n", DATA, "deployment/redis", "--",
        "sh", "-c", "REDISCLI_AUTH=$PASSWORD redis-cli GET orders:latest",
    )
    if order["item"] not in cached:
        raise RuntimeError("the list is not cached in Redis")
    wait_until(lambda: queued() > waiting, "no new message in RabbitMQ", 30)
    return f"order {order['id']} is in PostgreSQL, Redis and RabbitMQ"


def pod_termination():
    old = pod()["metadata"]["name"]
    kubectl("delete", "pod", old, "-n", APP, "--wait=false")
    wait_until(lambda: pod()["metadata"]["name"] != old, "no replacement pod")
    return f"replaced and ready in {wait_until(is_ready, 'dev is not ready')}s"


def container_restart():
    before = restarts()
    code = "import os; os.kill(1, 15)"
    kubectl("exec", "-n", APP, pod()["metadata"]["name"], "--", "python", "-c", code, check=False)
    wait_until(lambda: restarts() > before, "the container did not restart")
    return f"restarted and ready in {wait_until(is_ready, 'dev is not ready')}s"


def cache_outage():
    kubectl("scale", "deployment/redis", "-n", DATA, "--replicas=0")
    try:
        wait_until(
            lambda: (readiness() or {}).get("dependencies", {}).get("redis") == "unavailable",
            "the outage was not reported",
        )
        order = through_website("/orders", {"item": "during-cache-outage", "quantity": 1})
    finally:
        kubectl("scale", "deployment/redis", "-n", DATA, "--replicas=1")
    recovered = wait_until(is_ready, "dev is not ready")
    return f"reported as degraded, order {order['id']} still worked, recovered in {recovered}s"


def database_outage():
    kubectl("scale", "statefulset/postgres", "-n", DATA, "--replicas=0")
    try:
        removed = wait_until(lambda: receiving_traffic() == 0, "the pod still receives traffic")
    finally:
        kubectl("scale", "statefulset/postgres", "-n", DATA, "--replicas=1")
    recovered = wait_until(is_ready, "dev is not ready")
    return f"readiness failed, traffic stopped after {removed}s, recovered in {recovered}s"


def liveness_failure():
    name = "liveness-test"
    container = {
        "name": "app",
        "image": pod()["spec"]["containers"][0]["image"],
        "livenessProbe": {
            "httpGet": {"path": "/no-such-page", "port": 8000},
            "initialDelaySeconds": 5,
            "periodSeconds": 2,
            "failureThreshold": 2,
        },
        "resources": {"limits": {"cpu": "250m", "memory": "128Mi"}},
    }
    manifest = {
        "apiVersion": "v1",
        "kind": "Pod",
        "metadata": {"name": name, "namespace": "default"},
        "spec": {"containers": [container], "terminationGracePeriodSeconds": 2},
    }
    path = "jsonpath={.status.containerStatuses[0].restartCount}"
    kubectl("create", "-f", "-", stdin=json.dumps(manifest))
    try:
        seconds = wait_until(
            lambda: int(kubectl("get", "pod", name, "-n", "default", "-o", path) or 0) > 0,
            "Kubernetes did not restart it",
        )
    finally:
        kubectl("delete", "pod", name, "-n", "default", "--wait=false")
    return f"Kubernetes restarted the container after {seconds}s"


TESTS = (
    order_reaches_every_service,
    pod_termination,
    container_restart,
    cache_outage,
    database_outage,
    liveness_failure,
)


def main():
    wait_until(is_ready, "dev is not healthy, so no test ran", 60)
    for test in TESTS:
        name = test.__name__.replace("_", " ")
        try:
            detail, ok = test(), True
        except (RuntimeError, ValueError, KeyError, IndexError, StopIteration) as error:
            detail, ok = str(error) or type(error).__name__, False
        results.append({"test": name, "ok": ok, "detail": detail})
        print(f"[{'PASS' if ok else 'FAIL'}] {name}: {detail}", flush=True)

    passed = all(result["ok"] for result in results)
    record = {
        "time": datetime.now(UTC).isoformat(timespec="seconds"),
        "result": "PASS" if passed else "FAIL",
        "tests": results,
    }
    with Path("evidence/failure-tests.jsonl").open("a", newline="\n") as file:
        file.write(json.dumps(record) + "\n")
    print("RESULT:", record["result"])
    sys.exit(0 if passed else 1)


if __name__ == "__main__":
    try:
        main()
    except RuntimeError as error:
        sys.exit(f"[FAIL] {error}")
