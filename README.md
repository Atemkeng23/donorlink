# DonorLink

[![CI](https://github.com/Atemkeng23/donorlink/actions/workflows/ci.yml/badge.svg)](https://github.com/Atemkeng23/donorlink/actions/workflows/ci.yml)
![License](https://img.shields.io/badge/license-MIT-green)
![Python](https://img.shields.io/badge/python-3.12-blue)

DonorLink helps blood donation centres know, at any time, how many units of each blood type they hold, and stops donors from booking a donation too early. It is a FastAPI service backed by PostgreSQL, shipped as a container and deployed to Kubernetes on Azure, with the whole delivery chain automated.

## The problem

A blood centre must never run out of O- (the universal donor type) and must not take blood from a donor too often. Today many centres track stock in spreadsheets and learn about a shortage when a hospital asks for units that are not there.

DonorLink answers three questions:

- **How much blood do we have?** Stock per centre and per blood type, with a `low` and a `critical` level.
- **Can this donor give blood on that date?** Appointments are refused before the minimum interval between two donations (56 days by default).
- **Are we about to run out?** Stock levels are Prometheus metrics, so an alert fires before the shelf is empty.

Donors are **pseudonymous**: the API stores a random code, a blood type and the date of the last donation. No name, no contact details, no health record.

## Project status

| Step | Content | State |
|---|---|---|
| 1 | API, tests, Docker image, local stack with PostgreSQL | Done |
| 2 | CI: lint, tests, Trivy, image published to GHCR, signed, with an SBOM | Done |
| 3 | Helm chart: probes, autoscaling, NetworkPolicy, PostgreSQL, alert rules | Done |
| 4 | Terraform: AKS cluster on Azure with remote state and OIDC | Done |
| 5 | Deployment to AKS from GitHub Actions, smoke test after deploy | Planned |
| 6 | Observability: dashboards, SLOs, stock and error alerts | Planned |
| 7 | Jenkins pipeline | Planned |
| 8 | End-to-end demo, release, `terraform destroy` | Planned |

## API

| Method and path | Purpose |
|---|---|
| `GET /health` | Liveness: the process answers |
| `GET /ready` | Readiness: the database answers too |
| `POST /centres`, `GET /centres` | Donation centres; a new centre starts with every blood type at 0 |
| `POST /donors`, `GET /donors/{code}` | Pseudonymous donors and their next eligible date |
| `POST /appointments` | Book a donation; refused in the past (422) or before the interval (409) |
| `POST /donations` | Record a donation: +1 unit of the donor's blood type |
| `POST /stock/issue` | Send units to a hospital; refused if the stock is too low (409) |
| `GET /stock?centre=CODE` | Stock with its status: `ok`, `low`, `critical` |
| `GET /metrics` | Prometheus metrics |

Interactive documentation: `http://127.0.0.1:8000/docs`.

## Run it locally

```powershell
Copy-Item .env.example .env      # then set your own POSTGRES_PASSWORD
docker compose up -d --build
bash scripts/smoke-test.sh http://127.0.0.1:8000
```

The smoke test creates a centre, a donor and a donation, then checks the business rules and the metrics. Its output is kept in [docs/evidence](docs/evidence).

## Development

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements-dev.txt
.venv\Scripts\ruff check .
.venv\Scripts\python -m pytest
```

Tests run against SQLite. Production uses PostgreSQL through the same SQLAlchemy models.

## Configuration

| Variable | Default | Meaning |
|---|---|---|
| `DATABASE_URL` | `sqlite:///./donorlink.db` | SQLAlchemy URL, PostgreSQL in production |
| `MIN_DAYS_BETWEEN_DONATIONS` | `56` | Minimum interval between two whole blood donations |
| `LOW_STOCK_UNITS` | `10` | At or below this level the stock is `low` |
| `CRITICAL_STOCK_UNITS` | `3` | At or below this level the stock is `critical` |

## Metrics

| Metric | Type | Labels |
|---|---|---|
| `http_requests_total` | counter | `method`, `route`, `status` |
| `http_request_duration_seconds` | histogram | `method`, `route` |
| `donorlink_stock_units` | gauge | `centre`, `blood_type` |
| `donorlink_donations_total` | counter | `blood_type` |
| `donorlink_units_issued_total` | counter | `blood_type` |
| `donorlink_appointments_booked_total` | counter | none |
| `donorlink_appointments_rejected_total` | counter | `reason` |

The stock gauge is read from the database at scrape time, so every replica reports the same value: queries use `max by (centre, blood_type)`. Routes are labelled with their template and unknown URLs with `unmatched`, which keeps the number of series bounded.

## Deployment (continuous delivery)

`.github/workflows/deploy.yml` deploys to AKS:

- **automatically** after a green CI run on `main`, when the repository variable `DEPLOY_ENABLED` is `true` (it is switched off when the cluster is destroyed);
- **manually** for any image tag already published, which is also how a rollback is done.

Each run:

1. verifies the cosign signature of the image: only images signed by the CI of this repository on `main` can be deployed;
2. logs in to Azure with OIDC as the deploy identity (no stored secret), in the protected `production` environment;
3. gets an Entra ID kubeconfig with kubelogin;
4. creates the database secret on the first deploy only (random, never printed);
5. runs `helm upgrade --install --rollback-on-failure --wait`, so a failed release is rolled back automatically;
6. runs `scripts/smoke-test.sh` through the API server.

The LoadBalancer only accepts the CIDR ranges of the `ALLOWED_CIDRS` variable.

One-time platform setup after `terraform apply`, run by the operator: `bash scripts/bootstrap-aks.sh` (kube-prometheus-stack and the application namespace). The deploy identity has no right outside the `donorlink` namespace, so cluster-wide components are installed here.

## Observability

The chart ships a Grafana dashboard (`deploy/helm/donorlink/dashboards/donorlink.json`) as a labelled ConfigMap, picked up by the Grafana sidecar:

- **Blood supply**: units in stock per blood type with red (≤ 3), orange (≤ 10) and green thresholds, blood types in critical stock, donations and units sent to hospitals per hour, refused bookings.
- **Service health**: pods up, availability and latency SLIs against their targets, and the RED panels (rate by route, 5xx ratio, p50 and p95 latency).

`scripts/demo-data.py` loads realistic data: three Italian hospital blood centres, 120 donors following the European blood type distribution, donations, units sent to hospitals and bookings refused by the 56-day rule.

## Kubernetes

The Helm chart in `deploy/helm/donorlink` installs the whole application:

| Object | Details |
|---|---|
| API `Deployment` | 2 replicas minimum, rolling update with `maxUnavailable: 0`, startup, liveness (`/health`) and readiness (`/ready`, checks the database) probes |
| `HorizontalPodAutoscaler` | 2 to 4 replicas at 70% CPU |
| `PodDisruptionBudget` | at least 1 API pod during node maintenance |
| PostgreSQL `StatefulSet` | image pinned by digest, persistent volume, runs as the `postgres` user |
| `NetworkPolicy` | default deny; the database only accepts the API pods on port 5432 |
| `ServiceMonitor`, `PrometheusRule` | scraping every 15 s, SLO recording rules and alerts (see below) |

Every container runs as non-root with a read-only root filesystem, no Linux capabilities, the `RuntimeDefault` seccomp profile and no service account token. The chart refuses to render without `image.tag`, so nothing can be deployed with `latest`. The database password lives in a Kubernetes Secret created at deploy time, never in Git.

Local install on a kind cluster with kube-prometheus-stack:

```bash
kubectl create namespace donorlink
kubectl -n donorlink create secret generic donorlink-db --from-literal=password="$(openssl rand -hex 16)"
helm upgrade --install donorlink deploy/helm/donorlink -n donorlink --set image.tag=<short SHA> --wait
kubectl -n donorlink port-forward svc/donorlink-api 18000:80
bash scripts/smoke-test.sh http://127.0.0.1:18000
```

Tested on kind: smoke test passed, both API pods scraped by Prometheus, 9 rules loaded, and `DonorLinkStockCritical` went pending for the test centre that had no stock ([log](docs/evidence/03-kind-helm-smoke-test.log)).

## Alerts

| Alert | Condition | Severity |
|---|---|---|
| `DonorLinkApiDown` | no API target up for 2 min | critical |
| `DonorLinkHighErrorRate` | 5xx ratio above 5% for 5 min | critical |
| `DonorLinkHighLatency` | p95 above 500 ms for 10 min | warning |
| `DonorLinkStockCritical` | 3 units or fewer of a blood type for 5 min | critical |
| `DonorLinkStockLow` | 4 to 10 units for 15 min | warning |

Each alert links to its section of the [runbook](docs/runbook.md).

## Infrastructure (Terraform)

`infra/terraform` creates the Azure side, with its state in the existing `rg-tfstate` storage account (Entra ID access, no storage key):

| Resource | Why |
|---|---|
| Resource group `rg-donorlink-prod` | everything of the project, deleted in one `terraform destroy` |
| AKS `aks-donorlink-prod` | Free tier, 2 nodes `Standard_B2s_v2` (the subscription allows 4 vCPUs), Azure CNI overlay with Cilium so the NetworkPolicies are enforced |
| Entra ID only | local admin account disabled, Kubernetes RBAC through Azure roles |
| Managed identity `id-donorlink-prod-deployer` | used by the deploy workflow through OIDC; the federated credential only trusts jobs of this repository in the `production` environment |
| Role assignments | operator: cluster admin; deploy identity: read the kubeconfig and administer the `donorlink` namespace, nothing else |

CI (`.github/workflows/terraform.yml`) checks `terraform fmt`, `terraform validate` and scans the code with Trivy. One finding is accepted and documented in `infra/terraform/.trivyignore`: the API server accepts any source IP, because GitHub-hosted runners have changing IPs. Access still needs an Entra ID token. A long-lived production cluster would be private, with a self-hosted runner.

Automatic upgrades are off on purpose: an upgrade needs a surge node, and the quota is fully used. The cluster only lives for the demo.

```powershell
cd infra/terraform
terraform init
terraform plan -out tfplan     # 7 resources to add
terraform apply tfplan
# ... demo ...
terraform destroy
```

## CI pipeline

`.github/workflows/ci.yml` runs on every pull request and on every push to `main`, with read-only permissions by default:

| Job | What it does |
|---|---|
| Lint and test | `ruff check`, `ruff format --check`, `pytest` with a JUnit report |
| Validate Helm chart and Prometheus rules | `helm lint`, kubeconform `-strict` on the rendered chart (CRDs included), `promtool check rules` |
| Build, scan and smoke test | builds the image, fails on any fixable HIGH or CRITICAL vulnerability (Trivy), generates a CycloneDX SBOM, starts the Compose stack with PostgreSQL and runs `scripts/smoke-test.sh` |
| Publish and sign (only `main`) | pushes `ghcr.io/atemkeng23/donorlink:<short SHA>`, signs the digest with cosign (keyless, Sigstore) and attaches the SBOM as an attestation |

Images are tagged with the commit SHA, never `latest`, so a deployment always names the exact code it runs. Every action is pinned to a commit SHA, and Dependabot proposes updates for pip, GitHub Actions and the base image.

Verify an image (cosign 3 or later, which reads the new bundle format):

```bash
cosign verify ghcr.io/atemkeng23/donorlink:<tag>   --certificate-identity-regexp 'https://github.com/Atemkeng23/donorlink/'   --certificate-oidc-issuer https://token.actions.githubusercontent.com
```

## Security

- The container runs as UID 10001, never as root. The base image is pinned by digest.
- No secret in Git: `.env` is ignored, `.env.example` only documents the variable.
- Donors are pseudonymous (see above).

## License

[MIT](LICENSE)
