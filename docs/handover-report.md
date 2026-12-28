# Handover report: DEVOPS-5928

28 December 2026. Repository:
<https://github.com/alifarouk000000/atlas-commerce-platform>

The platform is built and all 20 acceptance criteria have evidence below. Two
approvals are still needed before the ticket is Done: **QA** and the **Platform
Engineering Manager**. It costs nothing to run and needs no cloud account.

## What is running

| Environment | Branch | Backend | Frontend | Address | How it deploys |
|---|---|---|---|---|---|
| `atlas-dev` | `develop` | 0.4.0 | 0.1.2 | <http://dev.atlas.localhost:8080> | Automatically after a merge |
| `atlas-staging` | `main` | 0.4.0 | 0.1.2 | <http://staging.atlas.localhost:8080> | Automatically after a merge |
| `atlas-production` | `main` | 0.4.0 | 0.1.2 | <http://atlas.localhost:8080> | Only after a person types `approve` |

The addresses open only on the computer that runs the cluster.

## CI/CD architecture

```mermaid
flowchart TD
  A[Feature branch] --> B[Pull request into develop]
  B --> C[Lint, unit and integration tests]
  B --> D[Dependency and secret scan, chart and Ansible checks]
  C & D --> E[Build and scan both images]
  E -->|a fixable high or critical vulnerability| X[Merge blocked]
  E -->|all checks green| F[Merge into develop]
  R[release.py: build, scan, push, record digest] --> G[(Local registry)]
  F --> H[ArgoCD deploys dev]
  G --> H
  H --> I[Verification job]
  I -->|fails| J[Revert in Git]
  I -->|passes| K[Pull request into main]
  K --> L[ArgoCD deploys staging]
  L --> M[approve_production.py]
  M -->|a person approves| N[ArgoCD deploys production by digest]
```

The infrastructure diagram is in the [README](../README.md#architecture).

## Acceptance criteria

| ID | Result | Evidence |
|---|---|---|
| AC-01 to AC-06 | Pass | GitHub Actions runs on every pull request. Three checks are required to merge. |
| AC-07 | Pass | [releases.jsonl](../evidence/releases.jsonl), published to the local registry |
| AC-08 | Pass | [Applications screenshot](screenshots/argocd.png) |
| AC-09 | Pass | `values-dev.yaml`, `values-staging.yaml` and `values-production.yaml` in each chart |
| AC-10 | Pass | ArgoCD runs a verification job after every backend sync; [deployments.jsonl](../evidence/deployments.jsonl) |
| AC-11, AC-12 | Pass | [deployments.jsonl](../evidence/deployments.jsonl), 27 December: `0.2.0-broken` failed at 14:04 UTC and 0.1.0 passed at 14:10 after the revert |
| AC-13 | Pass | [Prometheus targets](screenshots/prometheus-targets.png) |
| AC-14 | Pass | Six dashboards in [screenshots](screenshots) |
| AC-15 | Pass | [loki-logs.json](../evidence/loki-logs.json) |
| AC-16 | Pass, with a limit below | [alert-delivery.txt](../evidence/alert-delivery.txt) |
| AC-17 | Pass | `scripts/test_policies.py` and [platform-tests.jsonl](../evidence/platform-tests.jsonl) |
| AC-18 | Pass | [backup-restore.jsonl](../evidence/backup-restore.jsonl) |
| AC-19 | Pass | `infra/`, `deploy/` and `ansible/` |
| AC-20 | Pass | [README](../README.md) and the runbooks beside this report |

Test and scan reports are attached to each GitHub Actions run. Trivy also blocked
a real problem: six vulnerabilities in the first frontend image
([details](../evidence/image-scan-blocked.md)).

## Failure and scaling tests

| Test | Result |
|---|---|
| Deleted pod | Ready again after 24.2 s |
| Stopped container | Ready again after 18.7 s |
| Redis stopped | Orders still worked; recovered in 5.2 s |
| PostgreSQL stopped | Traffic stopped after 24.5 s; recovered in 10.8 s |
| Failing liveness check | Container restarted after 14.5 s |
| Load on production | 2 to 4 pods in 44 s, back to 2 in 163 s; 3,261 requests, none failed |

Dev runs one backend pod, so a pod failure there interrupts the service.
Production runs at least two.

An earlier scaling test failed because the Kubernetes API stopped answering on
this 8 GB computer. The passing run used a lighter load.

## Known limits

- **Images are pushed from the developer's computer.** GitHub cannot reach a
  registry on a laptop. The same scan runs in both places.
- **Pull requests need no second approval**, because there is one maintainer.
- **Four alerts have never fired for real:** failed deployment, high error rate,
  high CPU and high memory. The other three were fired and delivered.
- **Alerts go to a local receiver**, not to email or Slack.
- **Requests can fail for about 25 seconds** when PostgreSQL stops, until
  Kubernetes removes the pod.
- **Backups are on the same cluster.** See
  [disaster recovery](disaster-recovery.md#known-limit).
- **The environments share one Redis password.** PostgreSQL and RabbitMQ have a
  separate user for each environment.
- **Everything runs on one node**, so this shows the design and not real high
  availability. Three environments with monitoring need about 4.5 GB for Docker;
  with 3.5 GB the cluster became unstable.
- **Addresses use HTTP, not HTTPS**, because they never leave the computer.

## To close the ticket

1. QA repeats "Check a deployment" in the
   [deployment runbook](deployment-runbook.md) and reviews the evidence.
2. The Platform Engineering Manager reviews the known limits and approves.
