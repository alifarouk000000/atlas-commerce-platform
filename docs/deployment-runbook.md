# Deployment runbook

Run every command from the repository root in PowerShell.

## Set up from nothing

Needs Docker Desktop, kind, kubectl, Helm, Terraform and Python 3.12. On Ubuntu
or WSL, `ansible/prepare.yml` installs them.

Docker needs about 4.5 GB of memory. On Windows, set it in `.wslconfig` in your
user folder, then run `wsl --shutdown` and start Docker Desktop again:

```
[wsl2]
memory=4608MB
```

1. Create the cluster and registry.

   ```powershell
   cd infra\terraform
   terraform init
   terraform apply
   cd ..\..
   docker compose -f infra\registry\compose.yaml up -d
   ```

2. Install the monitoring stack. It comes before ArgoCD because the application
   chart uses its ServiceMonitor type.

   ```powershell
   kubectl create namespace monitoring
   kubectl apply -f deploy\monitoring\alert-receiver.yaml
   helm upgrade --install monitoring oci://ghcr.io/prometheus-community/charts/kube-prometheus-stack --version 96.11.0 -n monitoring -f deploy\monitoring\values.yaml -f deploy\monitoring\values-alerting.yaml --wait --timeout 10m
   kubectl apply -f deploy\monitoring\alerts.yaml -f deploy\monitoring\dashboards.json -f deploy\monitoring\loki.yaml -f deploy\monitoring\fluent-bit.yaml
   ```

3. Install ArgoCD.

   ```powershell
   kubectl create namespace argocd
   kubectl apply -n argocd --server-side -f https://raw.githubusercontent.com/argoproj/argo-cd/v3.6.7/manifests/core-install.yaml
   kubectl wait -n argocd --for=condition=Ready pod --all --timeout=300s
   kubectl apply -f deploy\monitoring\argocd-metrics.yaml -f deploy\argocd
   ```

4. Install the ingress, the metrics server and the image policy.

   ```powershell
   helm upgrade --install traefik traefik --version 43.4.0 --repo https://traefik.github.io/charts -n ingress --create-namespace --skip-crds -f deploy\platform\traefik.yaml --wait
   helm upgrade --install metrics-server metrics-server --version 3.14.0 --repo https://kubernetes-sigs.github.io/metrics-server/ -n kube-system -f deploy\platform\metrics-server.yaml --wait
   kubectl apply -f deploy\platform\approved-images.yaml
   ```

5. Deploy production (see below), then give every environment its own database and
   test recovery.

   ```powershell
   .\.venv\Scripts\python scripts\setup_data_services.py
   .\.venv\Scripts\python scripts\test_backup_restore.py
   ```

## Release to dev

1. Commit your change on a `feature/*` branch.
2. Build, scan, push and record the release. For the frontend add `--app frontend`. Versions follow semantic versioning and
   are never reused.

   ```powershell
   .\.venv\Scripts\python scripts\release.py 0.4.0
   git add .
   git commit -m "chore: release 0.4.0 to dev"
   git push -u origin <branch>
   ```

3. Open a pull request into `develop` and merge it when the checks are green.

ArgoCD deploys within about three minutes. To deploy at once:

```powershell
kubectl annotate application atlas-dev -n argocd argocd.argoproj.io/refresh=normal --overwrite
```

## Promote to staging

1. On a new branch, set the same tag in
   `deploy\charts\atlas-backend\values-staging.yaml`, then merge it into `develop`.
   The frontend has its own file in `atlas-frontend`.
2. Open a pull request from `develop` into `main`. Merging it is the approval.

## Deploy to production

1. Set the tag **and digest** in `values-production.yaml` of the chart. Copy both
   from `evidence\releases.jsonl`. Merge into `develop`, then into `main`.
2. Check staging, then run this command on its own:

   ```powershell
   .\.venv\Scripts\python scripts\approve_production.py
   ```

3. Read the versions it shows and type `approve`. Anything else changes nothing.

Approvals are recorded in `evidence\production-approvals.jsonl`.

## Check a deployment

ArgoCD runs a verification job after every sync. Read its result:

```powershell
kubectl logs -n atlas-dev job/atlas-backend-verify
```

For the full check, which also records evidence:

```powershell
.\.venv\Scripts\python scripts\verify_deployment.py atlas-dev 0.4.0
```

To test the ingress, orders and image policy, and scaling in production:

```powershell
.\.venv\Scripts\python scripts\test_platform.py atlas-staging
.\.venv\Scripts\python scripts\test_platform.py atlas-production --autoscaling
```

`scripts\test_failures.py` stops services in dev on purpose and starts them again.

If any check fails, follow "Roll back an application release" in
[disaster-recovery.md](disaster-recovery.md).

## Open Grafana

```powershell
kubectl port-forward -n monitoring svc/monitoring-grafana 3001:80
```

Leave that window open and visit <http://localhost:3001>. The user is `admin`.
Copy the password to the clipboard from another window:

```powershell
$p = kubectl get secret monitoring-grafana -n monitoring -o jsonpath="{.data.admin-password}"
[Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($p)) | Set-Clipboard
```

## Remove everything

This permanently deletes the cluster, the database and its backups.

```powershell
docker compose -f infra\registry\compose.yaml down
cd infra\terraform
terraform destroy
```
