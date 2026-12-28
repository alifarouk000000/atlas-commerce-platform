"""Show what would change in production, ask a person, then deploy and record it."""

import getpass
import json
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

APPS = ("atlas-production", "atlas-production-frontend")


def kubectl(*args):
    result = subprocess.run(["kubectl", *args], capture_output=True, text=True)
    if result.returncode != 0:
        sys.exit(f"kubectl {' '.join(args[:4])} failed: {result.stderr.strip()[-600:]}")
    return result.stdout.strip()


def get(app):
    return json.loads(kubectl("get", "application", app, "-n", "argocd", "-o", "json"))


def pinned_images():
    """Read the approved values and check that each digest is a recorded release."""
    lines = Path("evidence/releases.jsonl").read_text().splitlines()
    releases = [json.loads(line) for line in lines]
    released = {(r.get("app", "backend"), r["version"], r["digest"]) for r in releases}
    images = {}
    for app in ("backend", "frontend"):
        text = read_from_main(f"deploy/charts/atlas-{app}/values-production.yaml")
        values = dict(line.strip().split(": ", 1) for line in text.splitlines() if ": " in line)
        if (app, values["tag"], values["digest"]) not in released:
            sys.exit(f"{app} {values['tag']} with this digest is not in evidence/releases.jsonl")
        images[app] = {"version": values["tag"], "digest": values["digest"]}
    return images


def read_from_main(path):
    """Read a file as it is on main, which is what production deploys."""
    result = subprocess.run(["git", "show", f"origin/main:{path}"], capture_output=True, text=True)
    if result.returncode != 0:
        sys.exit(f"{path} is not on main yet")
    return "\n".join(line for line in result.stdout.splitlines() if not line.startswith("#"))


def deploy(app, user):
    current = get(app)
    revision = current["status"]["sync"]["revision"]
    last_start = current["status"].get("operationState", {}).get("startedAt")
    operation = {
        "operation": {
            "initiatedBy": {"username": user},
            "sync": {
                "revision": revision,
                "prune": True,
                "syncOptions": current["spec"].get("syncPolicy", {}).get("syncOptions", []),
            },
        }
    }
    patch = json.dumps(operation)
    kubectl("patch", "application", app, "-n", "argocd", "--type=merge", "-p", patch)
    for _ in range(150):
        time.sleep(2)
        status = get(app)["status"]
        state = status.get("operationState", {})
        if state.get("startedAt") in (None, last_start):
            continue
        if state.get("phase") in ("Failed", "Error"):
            sys.exit(f"{app} failed: {state.get('message')}")
        if state.get("phase") == "Succeeded" and status["health"]["status"] == "Healthy":
            print(f"[PASS] {app} is healthy at {revision[:7]}", flush=True)
            return revision
    sys.exit(f"{app} is not healthy after 5 minutes")


def main():
    subprocess.run(["git", "fetch", "--quiet", "origin"], check=True)
    images = pinned_images()
    for app in APPS:
        kubectl(
            "annotate", "application", app, "-n", "argocd",
            "argocd.argoproj.io/refresh=normal", "--overwrite",
        )
    time.sleep(15)

    print("Production will run:")
    for app, image in images.items():
        print(f"  {app} {image['version']}  {image['digest'][:19]}")
    for app in APPS:
        print(f"  {app}: {get(app)['status']['sync']['status']}")
    if input('Type "approve" to deploy: ').strip() != "approve":
        sys.exit("Not approved. Nothing changed.")

    user = getpass.getuser()
    revisions = {app: deploy(app, user) for app in APPS}
    record = {
        "time": datetime.now(UTC).isoformat(timespec="seconds"),
        "approved_by": user,
        "revision": revisions[APPS[0]],
        "images": images,
    }
    with Path("evidence/production-approvals.jsonl").open("a", newline="\n") as file:
        file.write(json.dumps(record) + "\n")
    print("RESULT: PASS")


if __name__ == "__main__":
    main()
