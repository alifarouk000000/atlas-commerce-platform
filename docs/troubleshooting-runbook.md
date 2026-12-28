# Troubleshooting runbook

Start here:

```powershell
kubectl get pods -A
kubectl get applications -n argocd
docker stats --no-stream
```

## Problems we have met

| Symptom | Cause | Fix |
|---|---|---|
| `failed to connect to the docker API` | Docker Desktop is closed | Open it and wait for `Engine running`. |
| Terraform: `An Application Control policy has blocked this file` | Windows blocked an unsigned provider | Leave the protection on. The registry uses Docker Compose for this reason. |
| Push to `localhost:5001` times out | The registry is not running | `docker compose -f infra\registry\compose.yaml up -d` |
| Port 8000 returns `Not Found` | Another container uses the port | Find it with `docker ps`, or use another port. |
| ArgoCD shows `Degraded` | New pods are not becoming ready | See "A release does not become ready". |
| A manual `kubectl` change disappears | ArgoCD restores what is in Git | Make the change in Git. |
| Grafana rejects the password | The Secret changed after Grafana started | `kubectl rollout restart deployment/monitoring-grafana -n monitoring`, then copy the password again. |
| Port-forward: `Only one usage of each socket address` | An old port-forward is still open | Close it, or choose another local port. |
| Fluent Bit logs `no upstream connections available` | Loki is still starting | Wait two minutes and check again. |
| Pod creation says `atlas-approved-images` denied the request | The image is not from our registry, or production has no digest | Release it with `release.py`, and set the digest for production. |
| The site returns 404 on port 8080 | That environment is not deployed, or the address is wrong | `kubectl get ingress -A` |
| Orders return `Orders need a database` | The environment has no `atlas-backend` Secret | Run `scripts\setup_data_services.py`. |
| kubectl: `EOF`, while `docker exec atlas-control-plane kubectl --kubeconfig /etc/kubernetes/admin.conf get nodes` works | Docker Desktop lost its connection to the cluster | `docker restart atlas-control-plane`, then wait three minutes. Data is kept. |
| kubectl: `TLS handshake timeout` | The computer is out of memory | Wait three minutes, then see "Not enough memory". |
| `approve_production.py` says `Not approved` | Something other than `approve` was entered, often a pasted line | Run it again on its own. |
| Everything is slow, or probes fail at random | Docker is short of memory | See "Not enough memory". |

## A release does not become ready

```powershell
kubectl get pods -n atlas-dev
kubectl describe pod -n atlas-dev <pod>
kubectl logs -n atlas-dev <pod> --previous
kubectl logs -n atlas-dev job/atlas-backend-verify
```

- `ImagePullBackOff`: the tag is not in the registry. Run `release.py`.
- `CrashLoopBackOff`: read the previous logs.
- `0/1 Running`: a health check fails. `/health/ready` names the dependency.
- No pods at all: check the quota with `kubectl describe resourcequota -n atlas-dev`.

The old version keeps serving meanwhile. If the cause is not clear quickly, roll
back first and investigate afterwards.

## Find a request in the logs

Every response has an `X-Request-ID` header. In Grafana, open **Explore**, choose
**Loki** and run:

```
{namespace="atlas-dev"} |= "<request id>"
```

Kubernetes events are under `{job="events"}`.

## Alerts

```powershell
kubectl logs -n monitoring deployment/alert-receiver --tail=20
```

| Alert | First step |
|---|---|
| `AtlasAppUnavailable` | Check the pods, then roll back if a release caused it. |
| `AtlasPodCrashLooping` | Read the logs with `--previous`. |
| `AtlasDeploymentFailed` | Roll back the release. |
| `AtlasHighErrorRate` | Search Loki for `"level":"error"`. |
| `AtlasHighCpu`, `AtlasHighMemory` | Open the Container Resource Utilization dashboard. |
| `AtlasInsufficientReplicas` | Check for pending pods and the quota. |

## Not enough memory

Give Docker 4.5 GB, as the deployment runbook describes. With 3.5 GB the API
server timed out and pods failed their health checks. Close other programs and
containers, then pause Grafana if needed. Use `--replicas=1`
to bring it back:

```powershell
kubectl scale deployment/monitoring-grafana -n monitoring --replicas=0
```

To free the most, stop the monitoring
stack. This keeps Loki's stored logs but loses Prometheus history:

```powershell
helm uninstall monitoring -n monitoring
```

Install it again with step 2 of the deployment runbook.
