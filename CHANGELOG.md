# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [1.0.1] - 2026-12-01

Documentation only: the application, the chart and the infrastructure are unchanged since 1.0.0.

### Added
- Step-by-step guide in the README: prerequisites, tests, Docker Compose, kind, one-time GitHub setup, Azure apply, deployment and demo, destroy, Jenkins.
- Infrastructure diagram of the Azure resources created by Terraform.
- Screenshot of the first DonorLink build in Jenkins.

## [1.0.0] - 2026-12-01

### Added
- API for blood donation centres: centres, pseudonymous donors, appointments with the minimum interval between donations, donations and stock per blood type with `low` and `critical` levels.
- Prometheus metrics: HTTP requests and latency, stock per centre and blood type, donations, issued units, bookings.
- Tests (pytest, SQLite) and ruff lint.
- Docker image running as a non-root user, base image pinned by digest.
- Docker Compose stack with PostgreSQL and an end-to-end smoke test script.
- CI on GitHub Actions: lint, tests, Trivy scan, SBOM, smoke test with PostgreSQL, image published to GHCR and signed with cosign.
- Dependabot for pip, GitHub Actions and Docker.
- Helm chart: API with probes, HPA and PodDisruptionBudget, PostgreSQL StatefulSet, NetworkPolicies, ServiceMonitor and PrometheusRule.
- Prometheus rules: SLO recording rules, availability, error rate, latency and blood stock alerts, each with a runbook section.
- CI validation of the chart (helm lint, kubeconform) and of the rules (promtool).
- Terraform for Azure: AKS with Entra ID only and Cilium network policies, deploy identity federated with GitHub OIDC, least-privilege role assignments, remote state. CI runs fmt, validate and a Trivy scan.
- Deploy workflow: signature verification, OIDC login, Helm upgrade with automatic rollback, smoke test after each deployment.
- Grafana dashboard for blood supply and service health, shipped with the chart.
- Platform bootstrap script for AKS (kube-prometheus-stack) and a demo data loader.
- Jenkinsfile with the same quality gates for the local Jenkins lab; the smoke test only needs bash, curl and sed.
- First real deployment on AKS from GitHub Actions, with screenshots and evidence logs, followed by `terraform destroy`.

### Fixed
- Labelled counters (donations, issued units, refused bookings) start at 0, so `increase()` counts the first events. Found on AKS: the donation panels stayed flat after the first data load.
- 5xx ratio panel: soft maximum of 10% on the axis instead of an automatic scale up to 10000%.
- OIDC: the federated credential uses GitHub's immutable subject (owner and repository IDs).

[Unreleased]: https://github.com/Atemkeng23/donorlink/compare/v1.0.1...HEAD
[1.0.1]: https://github.com/Atemkeng23/donorlink/compare/v1.0.0...v1.0.1
[1.0.0]: https://github.com/Atemkeng23/donorlink/releases/tag/v1.0.0
