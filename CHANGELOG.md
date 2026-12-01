# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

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
