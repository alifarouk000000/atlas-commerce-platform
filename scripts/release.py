"""Build, scan, push and record a release, then point the dev environment at it."""

import argparse
import json
import re
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

SCANNER = "aquasec/trivy:0.77.0"


def run(*command):
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode != 0:
        sys.exit(f"{' '.join(command[:3])} failed:\n{(result.stderr or result.stdout)[-1500:]}")
    return result.stdout.strip()


def scan(image):
    """Stop the release if the image breaks the vulnerability policy."""
    print("Scanning the image", flush=True)
    result = subprocess.run(
        [
            "docker", "run", "--rm", "-v", "/var/run/docker.sock:/var/run/docker.sock",
            "-v", "trivy-cache:/root/.cache/trivy", SCANNER, "image", "--quiet",
            "--scanners", "vuln", "--severity", "HIGH,CRITICAL", "--ignore-unfixed",
            "--exit-code", "1", image,
        ],
        capture_output=True, text=True, encoding="utf-8",
    )
    if result.returncode != 0:
        report = (result.stdout or result.stderr).encode("ascii", "replace").decode()
        sys.exit(f"{report}\nNot released: the image did not pass the scan")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("version")
    parser.add_argument("--app", choices=["backend", "frontend"], default="backend")
    args = parser.parse_args()
    version = args.version
    repository = f"localhost:5001/atlas-{args.app}"
    values = Path(f"deploy/charts/atlas-{args.app}/values-dev.yaml")
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        sys.exit("Use a semantic version such as 0.3.0")
    if run("git", "status", "--porcelain"):
        sys.exit("Commit your changes first, so the image matches a commit")

    image = f"{repository}:{version}"
    exists = subprocess.run(
        ["docker", "manifest", "inspect", "--insecure", image], capture_output=True
    )
    if exists.returncode == 0:
        sys.exit(f"{image} already exists. Released versions never change")

    commit = run("git", "rev-parse", "HEAD")
    print(f"Building {image} from {commit[:7]}", flush=True)
    run(
        "docker", "build", "-t", image, "-t", f"{repository}:{commit[:12]}",
        "--build-arg", f"APP_VERSION={version}", "--build-arg", f"GIT_SHA={commit}", args.app,
    )
    scan(image)
    output = run("docker", "push", image)
    run("docker", "push", f"{repository}:{commit[:12]}")
    digest = re.search(r"digest: (sha256:[0-9a-f]{64})", output).group(1)
    run("docker", "pull", f"{repository}@{digest}")
    print(f"Pushed and verified {digest}")

    text = values.read_text()
    values.write_text(re.sub(r"tag: .*", f"tag: {version}", text), newline="\n")
    record = {
        "time": datetime.now(UTC).isoformat(timespec="seconds"),
        "app": args.app,
        "version": version,
        "commit": commit,
        "digest": digest,
    }
    with Path("evidence/releases.jsonl").open("a", newline="\n") as file:
        file.write(json.dumps(record) + "\n")
    print(f"RELEASED {version}. Commit and push to deploy it to dev")


if __name__ == "__main__":
    main()
