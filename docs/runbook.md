# DonorLink runbook

One section per alert. Each section answers: what it means for donors and hospitals, how to check, how to fix.

Useful commands:

```bash
kubectl -n donorlink get pods,svc,hpa
kubectl -n donorlink logs deploy/donorlink-api --tail=100
kubectl -n donorlink describe pod -l app.kubernetes.io/component=api
kubectl -n donorlink rollout history deploy/donorlink-api
```

## DonorLinkApiDown

**Impact:** donors cannot book, centres cannot record donations, stock is invisible. Highest priority.

1. `kubectl -n donorlink get pods`: are the API pods `Running` and `1/1`?
2. If they restart: `kubectl -n donorlink logs <pod> --previous`. A `database not ready` loop points to the database (next step).
3. Database: `kubectl -n donorlink get pod donorlink-db-0` and `kubectl -n donorlink logs donorlink-db-0`.
4. If the last deployment caused it, roll back: `helm -n donorlink rollback donorlink` (or redeploy the previous commit SHA tag).

## DonorLinkHighErrorRate

**Impact:** more than 5% of requests fail with a 5xx. At this rate, the 99.5% monthly error budget is gone in about 3 days.

1. Which route fails? In Prometheus: `sum by (route, status) (rate(http_requests_total{job="donorlink-api", status=~"5.."}[5m]))`.
2. Logs of the API pods around the start of the alert.
3. `/ready` returns 503 when the database is unreachable: check the database pod and its PersistentVolumeClaim.
4. Recent deployment? Roll back first, investigate after.

## DonorLinkHighLatency

**Impact:** p95 above 500 ms for 10 minutes; booking feels slow.

1. CPU throttling or saturation: `kubectl -n donorlink top pods`, HPA status `kubectl -n donorlink get hpa`.
2. If the HPA is at its maximum, raise `autoscaling.maxReplicas` or the CPU limit.
3. Slow queries: check the database pod resources and logs.

## DonorLinkStockCritical

**Impact:** 3 units or fewer of a blood type at a centre. A hospital request may not be served.

This is a business alert: the fix is not technical.

1. Confirm with `GET /stock?centre=<centre>`.
2. Notify the centre manager. They call donors of that blood type who are eligible (`next_eligible_on` today or earlier) and ask neighbouring centres for a transfer.
3. A new centre starts with every blood type at 0, so it fires until the first donations are recorded: expected during onboarding.

## DonorLinkStockLow

**Impact:** between 4 and 10 units. Not urgent yet.

Plan a donation drive for that blood type in the coming days.
