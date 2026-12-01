# DonorLink

[![CI](https://github.com/Atemkeng23/donorlink/actions/workflows/ci.yml/badge.svg)](https://github.com/Atemkeng23/donorlink/actions/workflows/ci.yml)
[![Terraform](https://github.com/Atemkeng23/donorlink/actions/workflows/terraform.yml/badge.svg)](https://github.com/Atemkeng23/donorlink/actions/workflows/terraform.yml)
![License](https://img.shields.io/badge/license-MIT-green)
![Python](https://img.shields.io/badge/python-3.12-blue)

DonorLink helps blood donation centres know, at any time, how many units of each blood type they hold, and stops donors from giving blood too often. It is a FastAPI service backed by PostgreSQL, delivered end to end: tested and signed by CI, packaged with Helm, deployed by GitHub Actions to Azure Kubernetes Service created with Terraform, and watched by Prometheus and Grafana with business alerts.

![Blood supply dashboard on AKS](docs/img/grafana-blood-supply-aks.png)

*Grafana on the real AKS deployment: units per blood type across three hospital blood centres (Milan, Turin, Rome). AB- and B- are below the critical level of 3 units.*

## The problem

A blood centre must never run out of O-, the type any patient can receive, and must not take blood from the same donor too often. Many centres still track stock in spreadsheets and discover a shortage when a hospital asks for units that are not on the shelf.

DonorLink answers three questions:

- **How much blood do we have?** Stock per centre and per blood type, with `low` (≤ 10 units) and `critical` (≤ 3 units) levels.
- **Can this donor give blood on that date?** Bookings and donations are refused before the minimum interval between two whole blood donations (56 days by default).
- **Are we about to run out?** Stock levels are Prometheus metrics, so an alert reaches the centre before the shelf is empty.

Donors are **pseudonymous**: the API stores a random code, a blood type and the date of the last donation. No name, no contact details, no health record.

## Architecture

```mermaid
flowchart LR
  subgraph gh[GitHub]
    PR[Pull request] --> CI[CI: lint, tests, chart and rule checks,<br/>Trivy, SBOM, smoke test]
    CI -->|main| PUB[Publish to GHCR<br/>+ cosign signature]
    PUB --> CD[Deploy workflow<br/>verify signature, OIDC, Helm, smoke test]
  end
  TF[Terraform] -->|creates| AKS
  subgraph az[Azure, Sweden Central]
    subgraph AKS[AKS, Entra ID only, Cilium]
      subgraph ns[namespace donorlink]
        API[API pods x2<br/>HPA, PDB] --> DB[(PostgreSQL<br/>StatefulSet)]
      end
      subgraph mon[namespace monitoring]
        P[Prometheus] --> G[Grafana]
        P --> AM[Alertmanager]
      end
      P -. scrapes .-> API
    end
  end
  CD -->|helm upgrade| ns
  U[Centre staff] -->|LoadBalancer,<br/>allowed IPs only| API
```

## What was built, and the proof

| Step | Content | Evidence |
|---|---|---|
| 1 | API, 18 tests, Docker image (non-root, base pinned by digest), Compose stack with PostgreSQL | [smoke test on Compose](docs/evidence/01-local-compose-smoke-test.log) |
| 2 | CI: lint, tests, Trivy, CycloneDX SBOM, image published to GHCR and signed with cosign | [signature verification](docs/evidence/02-cosign-verify.log) |
| 3 | Helm chart: probes, HPA, PodDisruptionBudget, NetworkPolicies, PostgreSQL, ServiceMonitor, alert rules, runbook | [deployment on kind](docs/evidence/03-kind-helm-smoke-test.log) |
| 4 | Terraform: AKS with Entra ID only, Cilium, OIDC deploy identity with least privilege, remote state | [terraform apply](docs/evidence/04-terraform-apply.log) |
| 5 | Continuous delivery from GitHub Actions: signature gate, OIDC login, Helm with automatic rollback, smoke test | [run on AKS](docs/img/deploy-workflow-aks.png) |
| 6 | Observability: Grafana dashboard (blood supply, RED, SLOs), stock and service alerts firing on AKS | [AKS deployment, alerts, NetworkPolicy test](docs/evidence/05-aks-deployment.log) |
| 7 | Jenkins pipeline with the same quality gates, for the local Jenkins lab | [build #1 in Jenkins](docs/img/jenkins-donorlink-stages.png) |
| 8 | Release v1.0.0, then `terraform destroy` | [terraform destroy](docs/evidence/06-terraform-destroy.log) |

### The demo on AKS

The deploy workflow verified the image signature, logged in to Azure with OIDC, installed the chart and ran the smoke test:

![Deploy workflow on AKS](docs/img/deploy-workflow-aks.png)

Prometheus on the cluster: service alerts inactive (healthy), business alerts firing for the blood types below their thresholds:

![Prometheus alerts on AKS](docs/img/prometheus-alerts-aks.png)

Service health on the same dashboard: 2 pods up, availability and latency SLIs at 100%, RED panels:

![Service health on AKS](docs/img/grafana-service-health-aks.png)

Checks made on the cluster before destroying it:

- smoke test and demo data from the operator's PC through the LoadBalancer, which only accepts the operator's IP;
- NetworkPolicy enforced by Cilium: from another namespace the API answers, the database is **blocked**; from the API pod the database answers;
- both API pods scraped, 9 rules loaded, `DonorLinkStockCritical` firing for 29 centre and blood type pairs.

## Step-by-step guide

The whole project can be reproduced with the steps below. Steps 1 to 3 cost nothing and run on a laptop; steps 4 to 7 create real Azure resources (about 0.25 to 0.30 € per hour) and end with their destruction.

### 0. Prerequisites

| Tool | Used for | Version used |
|---|---|---|
| Git, Docker Desktop | code, images, Compose | Docker 29 |
| Python | development and demo data | 3.12 |
| kind, kubectl, Helm | local Kubernetes | kind 0.33, kubectl 1.36, Helm 4.3 |
| Azure CLI, Terraform, kubelogin | Azure deployment | Terraform 1.17, kubelogin 0.2.22 |
| An Azure subscription with 4 vCPUs of quota, a GitHub account | cloud and CI/CD | |

The commands below are written for PowerShell; the `.sh` scripts run in Git Bash on Windows or in any Linux/macOS shell.

```powershell
git clone https://github.com/Atemkeng23/donorlink.git
cd donorlink
```

### 1. Develop and test

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements-dev.txt
.venv\Scripts\ruff check .
.venv\Scripts\ruff format --check .
.venv\Scripts\python -m pytest -v          # 18 tests, SQLite
```

### 2. Run the stack with Docker Compose

```powershell
Copy-Item .env.example .env                # then put your own POSTGRES_PASSWORD in .env
docker compose up -d --build               # API on http://127.0.0.1:8000, PostgreSQL 17
bash scripts/smoke-test.sh http://127.0.0.1:8000
python scripts/demo-data.py http://127.0.0.1:8000
start http://127.0.0.1:8000/docs           # interactive API documentation
docker compose down -v                     # stop and delete the data
```

The smoke test creates a centre, a donor and a donation, then checks the business rules and the metrics. It only needs bash, curl and sed, so the same script runs in CI, in Jenkins, after each deployment and on a workstation.

### 3. Deploy on a local Kubernetes cluster (kind)

```powershell
kind create cluster --name donorlink
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
helm upgrade --install kube-prometheus-stack prometheus-community/kube-prometheus-stack `
  --namespace monitoring --create-namespace --version 94.2.2 -f monitoring/values-aks.yaml --wait --timeout 15m
kubectl create namespace donorlink
kubectl -n donorlink create secret generic donorlink-db --from-literal=password=$(python -c "import secrets; print(secrets.token_hex(16))")
helm upgrade --install donorlink deploy/helm/donorlink -n donorlink --set image.tag=<short SHA> --wait
kubectl -n donorlink port-forward svc/donorlink-api 18000:80        # in a second terminal
bash scripts/smoke-test.sh http://127.0.0.1:18000
python scripts/demo-data.py http://127.0.0.1:18000
```

`<short SHA>` is any tag published by CI on `main`, for example the first 7 characters of the latest commit of `main`. The chart refuses to render without it, so `latest` can never be deployed. kind's default network plugin doesn't enforce NetworkPolicies; AKS with Cilium does.

### 4. One-time GitHub setup

1. **Settings > Environments > New environment** `production`, then **Deployment branches and tags: Selected branches** with the rule `main`.
2. In that environment, add these **variables** (none of them is a secret):

| Variable | Value |
|---|---|
| `AZURE_CLIENT_ID` | `terraform output -raw deployer_client_id` (after step 5; it changes after every `terraform apply`) |
| `AZURE_TENANT_ID` | `terraform output -raw tenant_id` |
| `AZURE_SUBSCRIPTION_ID` | `terraform output -raw subscription_id` |
| `AKS_RESOURCE_GROUP` | `rg-donorlink-prod` |
| `AKS_CLUSTER_NAME` | `aks-donorlink-prod` |
| `ALLOWED_CIDRS` | your public IP as `x.x.x.x/32` (comma separated if several) |

3. After the first CI run on `main`, make the package `ghcr.io/atemkeng23/donorlink` public (**Package settings > Change visibility**) so that AKS can pull it without credentials.
4. If you fork the project, update `github_oidc_repository` in `infra/terraform/variables.tf`: GitHub signs tokens with `owner@owner_id/repo@repo_id`, visible in the error message of a first failed login.

### 5. Create the Azure infrastructure

```powershell
az login
$env:ARM_SUBSCRIPTION_ID = az account show --query id -o tsv
cd infra/terraform
terraform init
terraform plan -out tfplan                 # 7 to add
terraform apply tfplan                     # about 7 minutes
terraform output                           # values for step 4
cd ../..
bash scripts/bootstrap-aks.sh              # kubeconfig (Entra ID), kube-prometheus-stack, namespace
```

Install kubelogin from its [GitHub releases](https://github.com/Azure/kubelogin/releases) or with `winget install --id Microsoft.Azure.Kubelogin`.

### 6. Deploy from GitHub Actions and demonstrate

1. **Actions > Deploy > Run workflow** on `main`, with the image tag to deploy (short SHA). The run verifies the cosign signature, logs in with OIDC, runs `helm upgrade --rollback-on-failure` and the smoke test.
2. Use the application through the load balancer (only from the IPs of `ALLOWED_CIDRS`):

```powershell
$ip = kubectl -n donorlink get svc donorlink-api -o jsonpath="{.status.loadBalancer.ingress[0].ip}"
bash scripts/smoke-test.sh http://$ip
python scripts/demo-data.py http://$ip
```

3. Open Grafana and Prometheus:

```powershell
kubectl -n monitoring port-forward svc/kube-prometheus-stack-grafana 13000:80
kubectl -n monitoring port-forward svc/kube-prometheus-stack-prometheus 19090:9090
$s = kubectl get secret -n monitoring -l app.kubernetes.io/component=admin-secret -o jsonpath="{.items[0].data.admin-password}"
[Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($s))   # Grafana password, user admin
```

Grafana: http://127.0.0.1:13000/d/donorlink. Prometheus alerts: http://127.0.0.1:19090/alerts. The stock alerts fire after 5 minutes for every blood type at 3 units or fewer.

To deploy automatically after every green CI on `main`, set the repository variable `DEPLOY_ENABLED` to `true`; set it back to `false` before destroying the cluster.

### 7. Destroy everything

```powershell
cd infra/terraform
terraform destroy                          # 7 destroyed, about 5 minutes
az group list --query "[].name" -o tsv     # rg-donorlink-prod must be gone
```

Only `rg-tfstate` (the state file) stays. Do it right after the demo: a forgotten cluster keeps costing money.

### 8. Run the pipeline in Jenkins (optional)

With the lab [jenkins-docker-setup](https://github.com/Atemkeng23/jenkins-docker-setup) running on http://127.0.0.1:8081:

1. **New Item** `donorlink`, type **Pipeline**.
2. **Pipeline script from SCM**, Git, `https://github.com/Atemkeng23/donorlink.git`, branch `*/main`, script path `Jenkinsfile`.
3. **Build Now**: lint and tests, chart and rules validation, image build, Trivy, smoke test with PostgreSQL.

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

| Variable | Default | Meaning |
|---|---|---|
| `DATABASE_URL` | `sqlite:///./donorlink.db` | SQLAlchemy URL, PostgreSQL in production |
| `MIN_DAYS_BETWEEN_DONATIONS` | `56` | Minimum interval between two whole blood donations |
| `LOW_STOCK_UNITS` | `10` | At or below this level the stock is `low` |
| `CRITICAL_STOCK_UNITS` | `3` | At or below this level the stock is `critical` |

## CI pipeline

`.github/workflows/ci.yml` runs on every pull request and every push to `main`, with read-only permissions by default:

| Job | What it does |
|---|---|
| Lint and test | `ruff check`, `ruff format --check`, `pytest` with a JUnit report |
| Validate Helm chart and Prometheus rules | `helm lint`, kubeconform `-strict` on the default and AKS renderings (CRDs included), `promtool check rules` |
| Build, scan and smoke test | image build, Trivy (fails on fixable HIGH or CRITICAL), CycloneDX SBOM, Compose stack with PostgreSQL and the smoke test |
| Publish and sign (`main` only) | `ghcr.io/atemkeng23/donorlink:<short SHA>`, cosign keyless signature of the digest, SBOM attached as an attestation |

`.github/workflows/terraform.yml` checks `terraform fmt`, `terraform validate` and scans the code with Trivy. Images are tagged with the commit SHA, never `latest`. Every action is pinned to a commit SHA; Dependabot proposes updates for pip, GitHub Actions and the base image.

Verify an image (cosign 3 or later reads the new bundle format):

```bash
cosign verify ghcr.io/atemkeng23/donorlink:<tag> \
  --certificate-identity-regexp '^https://github.com/Atemkeng23/donorlink/' \
  --certificate-oidc-issuer https://token.actions.githubusercontent.com
```

## Continuous delivery

`.github/workflows/deploy.yml` runs automatically after a green CI on `main` when the variable `DEPLOY_ENABLED` is `true` (off while no cluster exists), or manually with an image tag, which is also how a rollback is done. Each run:

1. verifies the cosign signature: only images signed by `ci.yml` on `main` of this repository can be deployed;
2. logs in to Azure with OIDC as the deploy identity, in the protected `production` environment (deployments only from `main`), with no stored secret;
3. gets an Entra ID kubeconfig with kubelogin;
4. creates the database secret on the first deploy only (random, never printed);
5. runs `helm upgrade --install --rollback-on-failure --wait`;
6. runs the smoke test through the API server.

One-time platform setup after `terraform apply`, by the operator: `bash scripts/bootstrap-aks.sh` installs kube-prometheus-stack and creates the namespace. The deploy identity has no right outside the `donorlink` namespace.

## Infrastructure (Terraform)

`infra/terraform` keeps its state in the existing `rg-tfstate` storage account (Entra ID access, no storage key).

```mermaid
flowchart TB
  dev([Operator<br/>az login + terraform]) -->|plan / apply / destroy| tf
  gh([GitHub Actions<br/>environment production]) -->|OIDC token| fic

  subgraph sub["Azure subscription, Sweden Central"]
    subgraph state["rg-tfstate (kept)"]
      tf[(Storage account<br/>donorlink.terraform.tfstate)]
    end

    subgraph rg["rg-donorlink-prod (created and destroyed by Terraform)"]
      aks["AKS aks-donorlink-prod<br/>Free tier, Kubernetes 1.36<br/>Entra ID only, Azure RBAC<br/>Azure CNI overlay + Cilium"]
      id["Managed identity<br/>id-donorlink-prod-deployer"]
      fic["Federated credential<br/>repo:owner@id/donorlink@id:environment:production"]
      fic --- id
    end

    subgraph mc["Node resource group (managed by AKS)"]
      vmss["Node pool system<br/>2 x Standard_B2s_v2"]
      lb["Standard load balancer<br/>+ public IP, allowed CIDRs only"]
      disk[("Managed disk 2 Gi<br/>PostgreSQL volume")]
    end
  end

  aks --> vmss
  aks --> lb
  aks --> disk
  id -->|Cluster User + RBAC Admin<br/>on namespace donorlink| aks
  dev -->|RBAC Cluster Admin| aks
  users([Centre staff]) --> lb
```


| Resource | Why |
|---|---|
| Resource group `rg-donorlink-prod` | everything of the project, deleted by one `terraform destroy` |
| AKS `aks-donorlink-prod` | Free tier, 2 × `Standard_B2s_v2` (the subscription allows 4 vCPUs), Azure CNI overlay with Cilium so the NetworkPolicies are enforced, local accounts disabled, Azure RBAC |
| Managed identity `id-donorlink-prod-deployer` | federated with GitHub OIDC; trusts only `repo:Atemkeng23@82878042/donorlink@1478583508:environment:production` |
| Role assignments | operator: cluster admin; deploy identity: kubeconfig and admin of the `donorlink` namespace only |

One Trivy finding is accepted in `infra/terraform/.trivyignore`: the API server accepts any source IP, because GitHub-hosted runners have changing IPs. Every call still needs an Entra ID token. A long-lived production cluster would be private, with a self-hosted runner. Automatic upgrades are off on purpose: an upgrade needs a surge node and the quota is fully used.

```powershell
cd infra/terraform
terraform init
terraform plan -out tfplan     # 7 to add
terraform apply tfplan
bash ../../scripts/bootstrap-aks.sh
# run the Deploy workflow, demo
terraform destroy              # 7 destroyed
```

## Kubernetes

| Object | Details |
|---|---|
| API `Deployment` | rolling update with `maxUnavailable: 0`; startup, liveness (`/health`) and readiness (`/ready`) probes; topology spread |
| `HorizontalPodAutoscaler`, `PodDisruptionBudget` | 2 to 4 replicas at 70% CPU (3 on AKS); at least 1 pod during maintenance |
| PostgreSQL `StatefulSet` | image pinned by digest, persistent volume (`managed-csi` on AKS) |
| `NetworkPolicy` | default deny; the database only accepts the API pods |
| `ServiceMonitor`, `PrometheusRule`, dashboard `ConfigMap` | scraped every 15 s; rules and Grafana dashboard ship with the chart |

Every container runs as non-root with a read-only root filesystem, no capabilities, the `RuntimeDefault` seccomp profile and no service account token. The chart refuses to render without `image.tag`.

## Observability

| Alert | Condition | Severity |
|---|---|---|
| `DonorLinkApiDown` | no API target up for 2 min | critical |
| `DonorLinkHighErrorRate` | 5xx ratio above 5% for 5 min | critical |
| `DonorLinkHighLatency` | p95 above 500 ms for 10 min | warning |
| `DonorLinkStockCritical` | 3 units or fewer of a blood type for 5 min | critical |
| `DonorLinkStockLow` | 4 to 10 units for 15 min | warning |

Each alert links to its section of the [runbook](docs/runbook.md): impact for donors and hospitals, checks, fix. SLOs: 99.5% of requests without a 5xx and 95% under 500 ms, precomputed by recording rules.

| Metric | Type | Labels |
|---|---|---|
| `http_requests_total`, `http_request_duration_seconds` | counter, histogram | `method`, `route` (template, `unmatched` for unknown URLs), `status` |
| `donorlink_stock_units` | gauge, read from the database at scrape time | `centre`, `blood_type` |
| `donorlink_donations_total`, `donorlink_units_issued_total` | counter | `blood_type` |
| `donorlink_appointments_booked_total`, `donorlink_appointments_rejected_total` | counter | `reason` for refusals |

## Jenkins

The [Jenkinsfile](Jenkinsfile) runs the same gates in the local lab [jenkins-docker-setup](https://github.com/Atemkeng23/jenkins-docker-setup): lint and tests, chart and rule validation, image build, Trivy, and a smoke test against PostgreSQL on a private Docker network created for each build. Build #1 of the `donorlink` job on `main`: 18 tests, 24 valid resources, 9 rules, 0 HIGH or CRITICAL vulnerability, smoke test passed.

![DonorLink pipeline in Jenkins](docs/img/jenkins-donorlink-stages.png)

## What went wrong, and what it taught

Real problems met while building and deploying, each fixed through a pull request:

| Problem | Cause | Fix |
|---|---|---|
| `cosign verify` found no signature | cosign 3 stores signatures in the new bundle format; cosign 2 can't read it | verify with cosign 3 or later |
| Azure refused the OIDC login (`AADSTS700213`) | GitHub now signs tokens with an immutable subject that includes owner and repository IDs | federated credential with `repo:owner@id/name@id:environment:production` |
| `use-kubelogin` failed | it resolved "latest" through the GitHub API | kubelogin pinned to v0.2.22 |
| Every `terraform plan` showed a change | Azure sets `max_surge = 10%` by default | declared in the code: the plan is empty after apply |
| Donation panels stayed at 0 after loading data | a labelled counter appears with its first value already counted, so `increase()` misses it | every labelled series starts at 0 when the process starts |
| The smoke test failed in Jenkins | it used `python3`, absent from the Jenkins image | rewritten with bash, curl and sed only |
| The cluster ran for about 8 hours | it stayed up during a long pause | destroy right after the demo; `DEPLOY_ENABLED` and the 5 € budget alert as guards |

## Cost

AKS Free tier with 2 × `Standard_B2s_v2`, a standard load balancer and small disks costs about 0.25 to 0.30 € per hour in Sweden Central. The project ran on Azure for one demo session and was destroyed right after; a budget alert at 5 € watches the subscription.

## Limitations and next steps

- Schema changes use `create_all`; a real service would use migrations (Alembic).
- PostgreSQL runs in the cluster with one replica; production would use Azure Database for PostgreSQL with backups.
- Alertmanager has no receiver: notifications to the centre (e-mail, SMS) need a secret from Azure Key Vault.
- The API has no authentication yet; centre staff would sign in through Entra ID.

## Repository layout

```text
app/                        FastAPI service (models, routes, metrics)
tests/                      pytest suite (SQLite)
deploy/helm/donorlink/      Helm chart, Prometheus rules, Grafana dashboard
deploy/helm/values-aks.yaml values for AKS
infra/terraform/            AKS, deploy identity, role assignments
monitoring/values-aks.yaml  kube-prometheus-stack values
scripts/                    smoke test, demo data, AKS bootstrap
docs/                       runbook, screenshots, evidence logs
.github/workflows/          ci.yml, terraform.yml, deploy.yml
Jenkinsfile                 Jenkins pipeline
```

## License

[MIT](LICENSE)
