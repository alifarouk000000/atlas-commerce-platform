# Security policy

## Vulnerabilities

Trivy scans dependencies, the repository and both container images on every pull
request. `release.py` scans again before it pushes. A high or critical vulnerability **that has a fix** blocks the merge.

| Severity | Action | Time limit |
|---|---|---|
| Critical, fix available | Blocks the merge. Update at once. | 24 hours |
| High, fix available | Blocks the merge. Update the package or base image. | 7 days |
| High or critical, no fix | Record it, limit exposure and check weekly. | Until fixed |
| Medium or low | Update with normal maintenance. | 90 days |

To fix a Python package, update the locked versions, run the tests and release:

```powershell
.\.venv\Scripts\python -m uv pip compile backend\requirements.in --upgrade --universal --python-version 3.12 --generate-hashes -o backend\requirements.txt
.\.venv\Scripts\python -m uv pip compile backend\requirements-dev.in -c backend\requirements.txt --upgrade --universal --python-version 3.12 --generate-hashes -o backend\requirements-dev.txt
```

## Secrets

- Never commit a password, token, state file or database dump.
- Database, broker and Grafana passwords are generated and kept in Kubernetes Secrets.
- If a secret is exposed, replace it first and clean up afterwards.

## Controls

| Area | Control |
|---|---|
| Branches | No direct pushes, force pushes or deletions on `main` and `develop`; three required checks |
| Workflow | Read-only token; third-party actions pinned to a commit |
| Containers | Non-root, read-only filesystem, no capabilities, resource limits |
| Namespaces | Restricted Pod Security Standard for the application namespaces and `atlas-data` |
| Images | Kubernetes refuses application images from outside our registry; production needs a digest |
| Data | Each environment has its own PostgreSQL and RabbitMQ user and cannot open another database |
| Network | Application traffic is denied unless a policy allows it |
| Access | `atlas-developers` can read workloads but not Secrets, and cannot change anything |

`scripts\test_policies.py` proves the network and access rules, and
`scripts\test_platform.py` proves the image rule.

## Accepted exceptions

- Pull requests need no second approval, because the repository has one
  maintainer. Set it to one as soon as a second person joins.
- Fluent Bit runs as root, with one capability, to read container log files.
- The environments share one Redis, which holds only 30-second copies of orders.
- The registry has no password. It listens only on this computer.
