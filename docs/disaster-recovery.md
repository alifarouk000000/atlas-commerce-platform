# Disaster recovery

Run every command from the repository root in PowerShell.

## Targets

| Item | Value |
|---|---|
| Recovery Point Objective (RPO) | 24 hours |
| Recovery Time Objective (RTO) | 30 minutes |
| Backup frequency | Daily at 02:00 UTC (`postgres-backup` CronJob) |
| Backup retention | 7 days |
| Recovery owner | Senior DevOps Engineer |
| Recovery check | `scripts/test_backup_restore.py`, monthly and after database changes |

On 27 December 2026 a test restore of 1,000 rows took 5.1 seconds and the
checksums matched. The evidence is in `evidence/backup-restore.jsonl`. A larger
database will take longer, so measure again as data grows.

## Known limit

Backups are stored on a volume inside the same cluster. They protect against bad
data changes, but **deleting the cluster deletes the backups too**. The CronJob
also misses its run while the computer is off. Copy a backup off the cluster
before any risky change:

```powershell
kubectl create job manual-backup -n atlas-data --from=cronjob/postgres-backup
kubectl wait -n atlas-data --for=condition=complete job/manual-backup --timeout=180s
kubectl logs -n atlas-data job/manual-backup
kubectl delete job manual-backup -n atlas-data
kubectl exec -n atlas-data postgres-0 -- pg_dump -U atlas -Fc -f /tmp/atlas.dump atlas
kubectl cp atlas-data/postgres-0:/tmp/atlas.dump atlas.dump
```

The last two commands save `atlas.dump` in the current folder. Move it somewhere
safe and do not commit it.

## Restore the database

**This replaces the current contents of the `atlas` database with the newest
backup.** Get approval from the recovery owner, and take a manual backup first if
the database still responds.

```powershell
kubectl delete job postgres-restore -n atlas-data --ignore-not-found
kubectl apply -f deploy\database\restore-job.yaml
kubectl wait -n atlas-data --for=condition=complete job/postgres-restore --timeout=300s
kubectl logs -n atlas-data job/postgres-restore
```

This restores dev. For staging or production, first change `PGDATABASE` in
`restore-job.yaml` to `atlas_staging` or `atlas_production`.

The restore runs in one transaction. If it fails, the existing data is unchanged.

## Roll back an application release

ArgoCD restores whatever Git says, so roll back in Git, not with `kubectl`.

```powershell
git switch develop
git pull
git switch -c hotfix/rollback
git revert --no-edit <commit that changed the image tag>
git push -u origin hotfix/rollback
```

Open a pull request, wait for the checks and merge it. Then confirm the version:

```powershell
.\.venv\Scripts\python scripts\verify_deployment.py atlas-dev <previous version>
```

## Recover a workload

| Problem | Action |
|---|---|
| Pod crashed or was deleted | Kubernetes recreates it. Check with `kubectl get pods -A`. |
| Resource changed or deleted by hand | ArgoCD restores it from Git. Check with `kubectl get applications -n argocd`. |
| Registry stopped | `docker compose -f infra\registry\compose.yaml up -d` |
| Computer restarted | Start Docker Desktop, then check `kubectl get nodes`. |

## Rebuild the whole cluster

This deletes every volume, including the database and its backups.

1. Copy the newest backup off the cluster if it is still reachable.
2. Run `terraform destroy` and then `terraform apply` in `infra\terraform`.
3. Start the registry with the Docker Compose command above. Its images are kept
   on a separate Docker volume.
4. Follow steps 2 to 5 of the [deployment runbook](deployment-runbook.md).
5. Copy the saved backup into the cluster and restore it.
6. Run `scripts\verify_deployment.py` for each environment.
