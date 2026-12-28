"""Save pictures of ArgoCD, Prometheus, Grafana and production for the handover report.

Needs Microsoft Edge and: python -m pip install playwright
"""

import base64
import html
import json
import re
import subprocess
import sys
import time
import urllib.request
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from playwright.sync_api import sync_playwright

FOLDER = Path("docs/screenshots")
GRAFANA = "http://127.0.0.1:13001"
PROMETHEUS = "http://127.0.0.1:19090"


def kubectl(*args):
    result = subprocess.run(["kubectl", *args], capture_output=True, text=True)
    if result.returncode != 0:
        sys.exit(f"kubectl {' '.join(args[:4])} failed: {result.stderr.strip()[-400:]}")
    return result.stdout


def problems():
    """List every application and pod that is not healthy."""
    command = ["kubectl", "get", "applications.argoproj.io,pods", "-A", "-o", "json"]
    result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8")
    if result.returncode != 0:
        return [f"kubectl says: {result.stderr.strip()[-200:]}"]
    found = []
    for item in json.loads(result.stdout)["items"]:
        name, status = item["metadata"]["name"], item.get("status", {})
        if item["kind"] == "Application":
            healthy = status.get("health", {}).get("status") == "Healthy"
        else:
            ready = any(
                c["type"] == "Ready" and c["status"] == "True" for c in status.get("conditions", [])
            )
            healthy = ready or status.get("phase") == "Succeeded"
        if not healthy:
            found.append(name)
    return found


def wait_until_healthy(minutes=15):
    """Pictures of a cluster that is still starting would prove nothing."""
    good = 0
    for _ in range(minutes * 4):
        found = problems()
        good = 0 if found else good + 1
        if good == 3:
            print("[PASS] every application and pod is healthy", flush=True)
            return
        print(f"Waiting: {', '.join(found[:4]) or 'checking again'}", flush=True)
        time.sleep(15)
    sys.exit("The cluster is not healthy, so no pictures were taken")


def fetch(url, headers=None):
    call = urllib.request.Request(url, headers=headers or {})
    with urllib.request.urlopen(call, timeout=10) as response:
        return response.read()


@contextmanager
def forward(service, ports, health):
    process = subprocess.Popen(
        ["kubectl", "port-forward", "-n", "monitoring", f"svc/{service}", ports],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        for _ in range(60):
            if process.poll() is not None:
                sys.exit(f"The port-forward to {service} stopped")
            try:
                fetch(health)
                break
            except OSError:
                time.sleep(1)
        else:
            sys.exit(f"{service} did not answer")
        yield
    finally:
        process.terminate()


def save(page, name, full_page=False):
    page.screenshot(path=FOLDER / f"{name}.png", full_page=full_page)
    print(f"[SAVED] {name}.png", flush=True)


def picture_commands(browser):
    """Show the real output of two status commands as one picture."""
    text = f"Captured {datetime.now(UTC):%d %B %Y %H:%M} UTC\n"
    for command in ("get applications -n argocd", "get pods -A"):
        text += f"\n> kubectl {command}\n{kubectl(*command.split())}"
    page = browser.new_page(viewport={"width": 1300, "height": 400})
    page.set_content(f"<pre style='font:14px Consolas,monospace'>{html.escape(text)}</pre>")
    save(page, "argocd", full_page=True)
    page.close()


def picture_page(browser, url, name, wait_for):
    page = browser.new_page(viewport={"width": 1400, "height": 900})
    page.goto(url, timeout=90000)
    page.get_by_text(wait_for).first.wait_for(timeout=60000)
    page.wait_for_timeout(3000)
    save(page, name, full_page=True)
    page.close()


def picture_dashboards(browser):
    encoded = kubectl(
        "get", "secret", "monitoring-grafana", "-n", "monitoring",
        "-o", "jsonpath={.data.admin-password}",
    )
    password = base64.b64decode(encoded).decode()
    login = base64.b64encode(f"admin:{password}".encode()).decode()
    headers = {"Authorization": f"Basic {login}"}
    found = json.loads(fetch(f"{GRAFANA}/api/search?type=dash-db&limit=500", headers))
    dashboards = [d for d in found if d["title"].startswith("Atlas /")]
    if len(dashboards) != 6:
        sys.exit(f"Expected 6 dashboards, found {len(dashboards)}")
    for item in dashboards:
        data = json.loads(fetch(f"{GRAFANA}/api/dashboards/uid/{item['uid']}", headers))
        grids = [panel["gridPos"] for panel in data["dashboard"]["panels"]]
        height = 160 + 38 * max(grid["y"] + grid["h"] for grid in grids)
        # The header stays in memory, so no password is typed, shown or saved
        page = browser.new_page(
            viewport={"width": 1600, "height": height}, extra_http_headers=headers
        )
        page.goto(f"{GRAFANA}/d/{item['uid']}?from=now-3h&to=now&kiosk", timeout=90000)
        page.get_by_text(data["dashboard"]["panels"][0]["title"]).first.wait_for(timeout=90000)
        page.wait_for_timeout(12000)
        name = re.sub(r"[^a-z0-9]+", "-", item["title"].split("/", 1)[1].lower()).strip("-")
        save(page, f"dashboard-{name}")
        page.close()


def main():
    FOLDER.mkdir(parents=True, exist_ok=True)
    wait_until_healthy()
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="msedge")
        picture_commands(browser)
        picture_page(browser, "http://atlas.localhost:8080", "production", "All systems")
        service = "monitoring-kube-prometheus-prometheus"
        with forward(service, "19090:9090", f"{PROMETHEUS}/-/ready"):
            picture_page(browser, f"{PROMETHEUS}/targets", "prometheus-targets", "atlas")
        with forward("monitoring-grafana", "13001:80", f"{GRAFANA}/api/health"):
            picture_dashboards(browser)
        browser.close()
    print("RESULT: PASS")


if __name__ == "__main__":
    main()
