# Atlas Commerce Platform

A local, zero-cost delivery platform: every change is tested and scanned in
GitHub Actions, deployed to Kubernetes by ArgoCD, checked automatically and
watched by Prometheus, Grafana and Loki.

## Architecture

```mermaid
flowchart LR
  dev[Developer] -->|pull request| gh[GitHub]
  gh -->|lint, tests, Trivy| ci[GitHub Actions]
  ci -->|required checks| gh
  dev -->|release.py| reg[(Local registry)]
  subgraph kind[Local kind cluster]
    argo[ArgoCD] --> d[atlas-dev]
    argo --> s[atlas-staging]
    mon[Prometheus, Grafana, Alertmanager, Loki]
    db[(PostgreSQL and backups)]
  end
  gh -->|develop and main| argo
  reg -->|images| kind
  d & s -->|metrics and logs| mon
```

| Branch | Environment | How a release gets there |
|---|---|---|
| `develop` | `atlas-dev` | Merge a pull request with green checks |
| `main` | `atlas-staging` | Merge `develop` into `main` |

## Repository

| Path | Contents |
|---|---|
| `backend/` | FastAPI service, tests and Dockerfile |
| `deploy/charts/` | Helm chart and settings for each environment |
| `deploy/argocd/` | ArgoCD project and applications |
| `deploy/monitoring/` | Monitoring settings, alerts, dashboards and logging |
| `deploy/database/` | PostgreSQL, backup and restore |
| `infra/` | Terraform cluster and local registry |
| `scripts/` | Release, verification and recovery tests |
| `evidence/` | Recorded results |

## Guides

- [Deployment](docs/deployment-runbook.md)
- [Troubleshooting](docs/troubleshooting-runbook.md)
- [Disaster recovery](docs/disaster-recovery.md)
- [Security policy](docs/security-policy.md)

## Not built yet

React frontend, Redis and RabbitMQ in the cluster, a production-like
environment, Ingress, autoscaling, Ansible setup and the full failure test
suite. The registry runs only on the developer's computer, so images are pushed
from there and not from GitHub Actions.
