"""Generate Grafana dashboards as Kubernetes ConfigMaps."""

import json
from pathlib import Path

NS = 'namespace=~"atlas-.*"'
CPU = f'rate(container_cpu_usage_seconds_total{{{NS},container!=""}}[5m])'
MEM = f'container_memory_working_set_bytes{{{NS},container!=""}}'
REQ = f"http_requests_total{{{NS}}}"
ERR = f'http_requests_total{{{NS},status=~"5.."}}'
BUCKET = f"http_request_duration_seconds_bucket{{{NS}}}"
LIMIT = f"kube_pod_container_resource_limits{{{NS},resource="
AVAILABLE = f"kube_deployment_status_replicas_available{{{NS}}}"
WANTED = f"kube_deployment_spec_replicas{{{NS}}}"
BADGE = (
    "![CI](https://github.com/alifarouk000000/atlas-commerce-platform"
    "/actions/workflows/ci.yml/badge.svg?branch="
)

# Stat panels where anything above zero is a problem
PROBLEM_COUNTS = {"Missing replicas", "Firing alerts"}

# Each panel: title, query, legend, unit, type
DASHBOARDS = {
    "Kubernetes Cluster Overview": [
        ("Nodes ready", 'sum(kube_node_status_condition{condition="Ready",status="true"})', "", "short", "stat"),
        ("Pods by phase", "sum by (phase) (kube_pod_status_phase)", "{{phase}}", "short", "timeseries"),
        ("Node CPU used", '1 - avg(rate(node_cpu_seconds_total{mode="idle"}[5m]))', "cpu", "percentunit", "timeseries"),
        ("Node memory used", "1 - node_memory_MemAvailable_bytes / node_memory_MemTotal_bytes", "memory", "percentunit", "timeseries"),
    ],
    "Application Performance": [
        ("Request rate", f"sum by (namespace) (rate({REQ}[5m]))", "{{namespace}}", "reqps", "timeseries"),
        ("5xx error ratio", f"(sum by (namespace) (rate({ERR}[5m])) or 0 * sum by (namespace) (rate({REQ}[5m]))) / sum by (namespace) (rate({REQ}[5m]))", "{{namespace}}", "percentunit", "timeseries"),
        ("p95 latency", f"histogram_quantile(0.95, sum by (namespace, le) (rate({BUCKET}[5m])))", "{{namespace}}", "s", "timeseries"),
        ("App targets up", f"min by (namespace) (up{{{NS}}})", "{{namespace}}", "short", "stat"),
    ],
    "CI-CD Pipeline Status": [
        ("CI status", f"main: {BADGE}main)\n\ndevelop: {BADGE}develop)", "", "", "text"),
        ("ArgoCD applications", "argocd_app_info", "{{name}}: {{sync_status}} / {{health_status}}", "short", "stat"),
        ("ArgoCD syncs in the last hour", "sum by (name, phase) (increase(argocd_app_sync_total[1h]))", "{{name}} {{phase}}", "short", "timeseries"),
    ],
    "Deployment Health": [
        ("Available replicas", AVAILABLE, "{{namespace}}", "short", "timeseries"),
        ("Missing replicas", f"{WANTED} - {AVAILABLE}", "{{namespace}}", "short", "stat"),
        ("Pod restarts in the last hour", f"sum by (namespace, pod) (increase(kube_pod_container_status_restarts_total{{{NS}}}[1h]))", "{{namespace}}/{{pod}}", "short", "timeseries"),
        ("Firing alerts", 'count by (alertname) (ALERTS{alertstate="firing",alertname=~"Atlas.*"}) or vector(0)', "{{alertname}}", "short", "stat"),
    ],
    "Container Resource Utilization": [
        ("CPU cores", f"sum by (namespace, pod) ({CPU})", "{{namespace}}/{{pod}}", "short", "timeseries"),
        ("CPU used of limit", f'sum by (namespace, pod) ({CPU}) / sum by (namespace, pod) ({LIMIT}"cpu"}})', "{{namespace}}/{{pod}}", "percentunit", "timeseries"),
        ("Memory", f"sum by (namespace, pod) ({MEM})", "{{namespace}}/{{pod}}", "bytes", "timeseries"),
        ("Memory used of limit", f'sum by (namespace, pod) ({MEM}) / sum by (namespace, pod) ({LIMIT}"memory"}})', "{{namespace}}/{{pod}}", "percentunit", "timeseries"),
    ],
    "HTTP API Performance": [
        ("Requests by path", f"sum by (path) (rate({REQ}[5m]))", "{{path}}", "reqps", "timeseries"),
        ("Requests by status", f"sum by (status) (rate({REQ}[5m]))", "{{status}}", "reqps", "timeseries"),
        ("p95 latency by path", f"histogram_quantile(0.95, sum by (path, le) (rate({BUCKET}[5m])))", "{{path}}", "s", "timeseries"),
        ("Requests in the last hour", f"sum by (path, status) (increase({REQ}[1h]))", "{{path}} {{status}}", "short", "stat"),
    ],
}


def build_panel(index, title, query, legend, unit, kind):
    panel = {
        "id": index + 1,
        "title": title,
        "type": kind,
        "gridPos": {"h": 9, "w": 12, "x": 12 * (index % 2), "y": 9 * (index // 2)},
    }
    if kind == "text":
        panel["options"] = {"mode": "markdown", "content": query}
        return panel
    source = {"type": "prometheus", "uid": "prometheus"}
    panel["datasource"] = source
    defaults = {"unit": unit, "min": 0}
    if unit == "percentunit":
        defaults["max"] = 1
    if kind == "stat":
        steps = [{"color": "blue", "value": None}]
        if title in PROBLEM_COUNTS:
            steps = [{"color": "green", "value": None}, {"color": "red", "value": 1}]
        defaults["thresholds"] = {"mode": "absolute", "steps": steps}
    panel["fieldConfig"] = {"defaults": defaults, "overrides": []}
    target = {"refId": "A", "datasource": source, "expr": query, "legendFormat": legend}
    if kind == "stat":
        target.update(instant=True, range=False)
    panel["targets"] = [target]
    return panel


def main():
    items = []
    for title, panels in DASHBOARDS.items():
        name = "atlas-" + title.lower().replace(" ", "-")
        dashboard = {
            "uid": name[:40],
            "title": f"Atlas / {title}",
            "tags": ["atlas"],
            "schemaVersion": 39,
            "refresh": "30s",
            "time": {"from": "now-1h", "to": "now"},
            "panels": [build_panel(i, *panel) for i, panel in enumerate(panels)],
        }
        items.append(
            {
                "apiVersion": "v1",
                "kind": "ConfigMap",
                "metadata": {
                    "name": name,
                    "namespace": "monitoring",
                    "labels": {"grafana_dashboard": "1"},
                },
                "data": {f"{name}.json": json.dumps(dashboard, indent=2)},
            }
        )
    output = Path(__file__).with_name("dashboards.json")
    manifest = {"apiVersion": "v1", "kind": "List", "items": items}
    output.write_text(json.dumps(manifest, indent=2) + "\n", newline="\n")
    print(f"Wrote {len(items)} dashboards to {output.name}")


if __name__ == "__main__":
    main()
