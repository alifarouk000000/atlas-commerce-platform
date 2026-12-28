# Atlas Commerce Platform

A local, zero-cost delivery platform: every change is tested and scanned in
GitHub Actions, deployed to Kubernetes by ArgoCD, checked automatically and
watched by Prometheus, Grafana and Loki.

## Architecture

```mermaid
flowchart LR
  dev[Developer] -->|pull request| gh[GitHub]
  gh <-->|tests and scans| ci[GitHub Actions]
  dev -->|release.py| reg[(Local registry)]
  user[Browser] --> tr
  subgraph kind[Local kind cluster]
    tr[Traefik ingress] --> envs
    argo[ArgoCD] --> envs
    subgraph envs[dev, staging and production]
      fe[React frontend] --> be[FastAPI backend]
    end
    be --> pg[(PostgreSQL and backups)]
    be --> rd[(Redis)]
    be --> mq[(RabbitMQ)]
    envs -->|metrics and logs| mon[Prometheus, Loki, Grafana, Alertmanager]
  end
  gh -->|develop and main| argo
  reg -->|images| envs
```

| Branch | Environment | How a release gets there |
|---|---|---|
| `develop` | `atlas-dev` | Merge a pull request with green checks |
| `main` | `atlas-staging` | Merge `develop` into `main` |
| `main` | `atlas-production` | Run `scripts\approve_production.py` and type `approve` |

## Repository

| Path | Contents |
|---|---|
| `backend/` | FastAPI service, tests and Dockerfile |
| `frontend/` | React page, tests and Dockerfile |
| `deploy/charts/` | Helm charts and settings for each environment |
| `deploy/argocd/` | ArgoCD project and applications |
| `deploy/monitoring/` | Monitoring settings, alerts, dashboards and logging |
| `deploy/platform/` | Ingress, metrics server and image policy |
| `deploy/database/` | PostgreSQL, Redis, RabbitMQ, backup and restore |
| `infra/` | Terraform cluster and local registry |
| `ansible/` | Prepares an Ubuntu or WSL machine |
| `scripts/` | Release, verification and recovery tests |
| `evidence/` | Recorded results |

## Guides

- [Handover report](docs/handover-report.md)
- [Deployment](docs/deployment-runbook.md)
- [Troubleshooting](docs/troubleshooting-runbook.md)
- [Disaster recovery](docs/disaster-recovery.md)
- [Security policy](docs/security-policy.md)

## Known limits

See the [handover report](docs/handover-report.md#known-limits). The main one: the
registry runs only on the developer's computer, so images are pushed from there
and not from GitHub Actions.
