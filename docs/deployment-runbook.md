# Deployment runbook

Run every command from the repository root in PowerShell.

## Set up from nothing

Needs Docker Desktop, kind, kubectl, Helm, Terraform and Python 3.12.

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

4. Create the database and test its recovery.

   ```powershell
   .\.venv\Scripts\python scripts\test_backup_restore.py
   ```

## Release to dev

1. Commit your change on a `feature/*` branch.
2. Build, push and record the release. Versions follow semantic versioning and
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
2. Open a pull request from `develop` into `main`. Merging it is the approval.

## Check a deployment

ArgoCD runs a verification job after every sync. Read its result:

```powershell
kubectl logs -n atlas-dev job/atlas-backend-verify
```

For the full check, which also records evidence:

```powershell
.\.venv\Scripts\python scripts\verify_deployment.py atlas-dev 0.4.0
```

If either fails, follow "Roll back an application release" in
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
