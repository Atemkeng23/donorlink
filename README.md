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
| 3 | Helm chart: probes, autoscaling, NetworkPolicy, PostgreSQL | Planned |
| 4 | Terraform: AKS cluster on Azure with remote state and OIDC | Planned |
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

## CI pipeline

`.github/workflows/ci.yml` runs on every pull request and on every push to `main`, with read-only permissions by default:

| Job | What it does |
|---|---|
| Lint and test | `ruff check`, `ruff format --check`, `pytest` with a JUnit report |
| Build, scan and smoke test | builds the image, fails on any fixable HIGH or CRITICAL vulnerability (Trivy), generates a CycloneDX SBOM, starts the Compose stack with PostgreSQL and runs `scripts/smoke-test.sh` |
| Publish and sign (only `main`) | pushes `ghcr.io/atemkeng23/donorlink:<short SHA>`, signs the digest with cosign (keyless, Sigstore) and attaches the SBOM as an attestation |

Images are tagged with the commit SHA, never `latest`, so a deployment always names the exact code it runs. Every action is pinned to a commit SHA, and Dependabot proposes updates for pip, GitHub Actions and the base image.

Verify an image:

```bash
cosign verify ghcr.io/atemkeng23/donorlink:<tag>   --certificate-identity-regexp 'https://github.com/Atemkeng23/donorlink/'   --certificate-oidc-issuer https://token.actions.githubusercontent.com
```

## Security

- The container runs as UID 10001, never as root. The base image is pinned by digest.
- No secret in Git: `.env` is ignored, `.env.example` only documents the variable.
- Donors are pseudonymous (see above).

## License

[MIT](LICENSE)
