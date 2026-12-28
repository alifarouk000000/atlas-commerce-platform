"""Test the ingress, the image policy and autoscaling against the running cluster."""

import argparse
import json
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

HOSTS = {
    "atlas-dev": "dev.atlas.localhost",
    "atlas-staging": "staging.atlas.localhost",
    "atlas-production": "atlas.localhost",
}
DIGEST = "sha256:" + "a" * 64


def kubectl(*args, stdin=None):
    return subprocess.run(["kubectl", *args], capture_output=True, text=True, input=stdin)


def request(host, path):
    call = urllib.request.Request(f"http://127.0.0.1:8080{path}", headers={"Host": host})
    with urllib.request.urlopen(call, timeout=10) as response:
        return response.read().decode()


def ingress(namespace):
    host = HOSTS[namespace]
    if 'id="root"' not in request(host, "/"):
        raise RuntimeError("the page did not load")
    version = json.loads(request(host, "/api/version"))["version"]
    return f"{host} serves the page and API {version}"


def unknown_host(_):
    try:
        request("unknown.localhost", "/")
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return "an unknown host gets 404"
    raise RuntimeError("an unknown host was served")


def admitted(namespace, image):
    """Ask the API server to check a pod without creating it."""
    container = {
        "name": "app",
        "image": image,
        "resources": {"limits": {"cpu": "10m", "memory": "16Mi"}},
        "securityContext": {
            "allowPrivilegeEscalation": False,
            "capabilities": {"drop": ["ALL"]},
        },
    }
    manifest = {
        "apiVersion": "v1",
        "kind": "Pod",
        "metadata": {"name": "policy-check", "namespace": namespace},
        "spec": {
            "containers": [container],
            "securityContext": {
                "runAsNonRoot": True,
                "seccompProfile": {"type": "RuntimeDefault"},
            },
        },
    }
    result = kubectl("create", "--dry-run=server", "-f", "-", stdin=json.dumps(manifest))
    if result.returncode != 0 and "atlas-approved-images" not in result.stderr:
        raise RuntimeError(result.stderr.strip()[-300:])
    return result.returncode == 0


def image_policy(namespace):
    released = "localhost:5001/atlas-backend:0.4.0"
    if admitted(namespace, "docker.io/library/nginx:latest"):
        raise RuntimeError("an outside image was accepted")
    if not admitted(namespace, f"{released}@{DIGEST}"):
        raise RuntimeError("a pinned image was refused")
    if admitted(namespace, released) == (namespace == "atlas-production"):
        raise RuntimeError("the digest rule is wrong for this namespace")
    rule = "and unpinned images are refused" if namespace == "atlas-production" else "are refused"
    return f"outside images {rule}"


def replicas(namespace):
    path = "jsonpath={.status.currentReplicas} {.status.desiredReplicas}"
    result = kubectl("get", "hpa", "atlas-backend", "-n", namespace, "-o", path)
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip()[-300:])
    return [int(number) for number in result.stdout.split()]


def wait_for(namespace, condition, problem, timeout):
    start = time.monotonic()
    while time.monotonic() - start < timeout:
        current = replicas(namespace)
        if current and condition(current[0]):
            return current[0], round(time.monotonic() - start)
        time.sleep(3)
    raise RuntimeError(f"{problem} after {timeout}s")


def autoscaling(namespace):
    host = HOSTS[namespace]
    before = replicas(namespace)[0]
    stop = threading.Event()
    sent, failed = [], []

    def load():
        while not stop.is_set():
            try:
                request(host, "/api/version")
                sent.append(1)
            except OSError:
                failed.append(1)

    threads = [threading.Thread(target=load, daemon=True) for _ in range(8)]
    for thread in threads:
        thread.start()
    try:
        peak, up = wait_for(namespace, lambda n: n > before, "it did not scale up", 240)
    finally:
        stop.set()
        for thread in threads:
            thread.join(timeout=15)
    _, down = wait_for(namespace, lambda n: n <= before, "it did not scale down", 420)
    if failed:
        raise RuntimeError(f"{len(failed)} of {len(sent) + len(failed)} requests failed")
    return f"{before} to {peak} pods in {up}s, back in {down}s, {len(sent)} requests, 0 failed"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("namespace", choices=HOSTS)
    parser.add_argument("--autoscaling", action="store_true")
    args = parser.parse_args()

    tests = [ingress, unknown_host, image_policy]
    if args.autoscaling:
        tests.append(autoscaling)
    results = []
    for test in tests:
        name = test.__name__.replace("_", " ")
        try:
            detail, ok = test(args.namespace), True
        except (RuntimeError, OSError, ValueError, KeyError, IndexError) as error:
            detail, ok = str(error) or type(error).__name__, False
        results.append({"test": name, "ok": ok, "detail": detail})
        print(f"[{'PASS' if ok else 'FAIL'}] {name}: {detail}", flush=True)

    passed = all(result["ok"] for result in results)
    record = {
        "time": datetime.now(UTC).isoformat(timespec="seconds"),
        "namespace": args.namespace,
        "result": "PASS" if passed else "FAIL",
        "tests": results,
    }
    with Path("evidence/platform-tests.jsonl").open("a", newline="\n") as file:
        file.write(json.dumps(record) + "\n")
    print("RESULT:", record["result"])
    sys.exit(0 if passed else 1)


if __name__ == "__main__":
    main()
