"""Verify a deployment beyond rollout status and record the result."""

import argparse
import json
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

LOG_ERRORS = ("Traceback", "ERROR", "CRITICAL", "[error]", "[emerg]")


def kubectl(*args):
    result = subprocess.run(["kubectl", *args], capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "kubectl failed")
    return result.stdout


def fetch(args, path):
    base = f"/api/v1/namespaces/{args.namespace}/services/{args.app}:http/proxy"
    return kubectl("get", "--raw", base + path)


def check_rollout(args):
    kubectl(
        "rollout", "status", f"deployment/{args.app}",
        "-n", args.namespace, f"--timeout={args.timeout}s",
    )
    return "rollout complete"


def check_replicas(args):
    data = json.loads(
        kubectl("get", "deployment", args.app, "-n", args.namespace, "-o", "json")
    )
    wanted = data["spec"]["replicas"]
    status = data["status"]
    ready = status.get("readyReplicas", 0)
    updated = status.get("updatedReplicas", 0)
    if not ready == updated == status.get("replicas", 0) == wanted:
        raise RuntimeError(f"wanted={wanted} ready={ready} updated={updated}")
    return f"{ready}/{wanted} ready"


def check_endpoints(args):
    label = f"kubernetes.io/service-name={args.app}"
    data = json.loads(
        kubectl("get", "endpointslices", "-n", args.namespace, "-l", label, "-o", "json")
    )
    ready = [
        endpoint
        for item in data["items"]
        for endpoint in item.get("endpoints") or []
        if endpoint.get("conditions", {}).get("ready")
    ]
    if not ready:
        raise RuntimeError("service has no ready endpoints")
    return f"{len(ready)} endpoints"


def check_health(args):
    if args.app == "atlas-frontend":
        if "id=\"root\"" not in fetch(args, "/"):
            raise RuntimeError("the page did not load")
        json.loads(fetch(args, "/api/health/ready"))
        return "page loads and reaches the API"
    fetch(args, "/health/live")
    fetch(args, "/health/ready")
    return "live and ready"


def check_version(args):
    if args.app == "atlas-frontend":
        image = kubectl(
            "get", "deployment", args.app, "-n", args.namespace,
            "-o", "jsonpath={.spec.template.spec.containers[0].image}",
        )
        actual = image.split("@")[0].rsplit(":", 1)[-1]
    else:
        actual = json.loads(fetch(args, "/version"))["version"]
    if actual != args.version:
        raise RuntimeError(f"expected {args.version}, serving {actual}")
    return actual


def check_logs(args):
    logs = kubectl(
        "logs", "-n", args.namespace,
        "-l", f"app.kubernetes.io/name={args.app}", "--tail=200",
    )
    bad = [line for line in logs.splitlines() if any(e in line for e in LOG_ERRORS)]
    if bad:
        raise RuntimeError(bad[0])
    return "no errors"


CHECKS = {
    "rollout": check_rollout,
    "replicas": check_replicas,
    "endpoints": check_endpoints,
    "health": check_health,
    "version": check_version,
    "logs": check_logs,
}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("namespace")
    parser.add_argument("version")
    parser.add_argument("--app", default="atlas-backend")
    parser.add_argument("--timeout", type=int, default=150)
    args = parser.parse_args()

    results = {}
    passed = True
    for name, check in CHECKS.items():
        try:
            detail, ok = check(args), True
        except (RuntimeError, ValueError, KeyError) as error:
            detail, ok = str(error), False
        passed = passed and ok
        results[name] = {"ok": ok, "detail": detail}
        print(f"[{'PASS' if ok else 'FAIL'}] {name}: {detail}")

    record = {
        "time": datetime.now(UTC).isoformat(timespec="seconds"),
        "namespace": args.namespace,
        "app": args.app,
        "version": args.version,
        "result": "PASS" if passed else "FAIL",
        "checks": results,
    }
    path = Path("evidence/deployments.jsonl")
    path.parent.mkdir(exist_ok=True)
    with path.open("a", encoding="utf-8", newline="\n") as file:
        file.write(json.dumps(record) + "\n")

    print(f"RESULT: {record['result']}")
    sys.exit(0 if passed else 1)


if __name__ == "__main__":
    main()
