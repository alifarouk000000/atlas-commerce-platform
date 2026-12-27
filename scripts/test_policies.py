"""Install the chart in a temporary namespace and prove its policies work."""

import subprocess
import sys

NS = "policy-test"
CHART = "deploy/charts/atlas-backend"
IMAGE = "localhost:5001/atlas-backend:0.2.0"
URL = f"http://atlas-backend.{NS}.svc/version"
PROBE = f"import urllib.request as u; print(u.urlopen('{URL}', timeout=5).status)"
failures = []


def run(*command, timeout=300):
    return subprocess.run(command, capture_output=True, text=True, timeout=timeout)


def report(name, ok, detail=""):
    print(f"[{'PASS' if ok else 'FAIL'}] {name} {detail}".rstrip(), flush=True)
    if not ok:
        failures.append(name)


def probe_from(namespace):
    return run(
        "kubectl", "run", "policy-probe", "-n", namespace, "--rm", "-i",
        "--restart=Never", f"--image={IMAGE}", "--command", "--",
        "python", "-c", PROBE,
    )


def can_i(verb, resource):
    result = run(
        "kubectl", "auth", "can-i", verb, resource, "-n", NS,
        "--as=test-user", "--as-group=atlas-developers",
    )
    return result.stdout.strip() == "yes"


def main():
    result = run(
        "helm", "install", "atlas-backend", CHART, "-n", NS, "--create-namespace",
        "-f", f"{CHART}/values-staging.yaml", "--set", "image.tag=0.2.0",
        "--wait", "--timeout", "3m",
    )
    report("install with quota and policies", result.returncode == 0, result.stderr[-400:])
    if result.returncode != 0:
        return

    base = f"/api/v1/namespaces/{NS}/services/atlas-backend:http/proxy/version"
    result = run("kubectl", "get", "--raw", base)
    report("API server proxy still works", "0.2.0" in result.stdout, result.stderr[-200:])

    result = probe_from("monitoring")
    report("monitoring can connect", "200" in result.stdout, result.stderr[-200:])

    result = probe_from("default")
    blocked = "timed out" in result.stdout + result.stderr
    report("other namespaces are blocked", blocked, "" if blocked else result.stdout[-200:])

    report("developers can read pods", can_i("get", "pods"))
    report("developers cannot delete pods", not can_i("delete", "pods"))
    report("developers cannot read secrets", not can_i("get", "secrets"))

    result = run("kubectl", "get", "pdb,resourcequota,limitrange", "-n", NS, "-o", "name")
    report("PDB, quota and limits exist", len(result.stdout.split()) == 3)


if __name__ == "__main__":
    try:
        main()
    finally:
        run("helm", "uninstall", "atlas-backend", "-n", NS)
        run("kubectl", "delete", "namespace", NS, "--timeout=120s")
    print("RESULT:", "FAIL" if failures else "PASS")
    sys.exit(1 if failures else 0)
