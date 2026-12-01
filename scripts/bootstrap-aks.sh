#!/usr/bin/env bash
# Platform setup of the AKS cluster, run once by the operator after `terraform apply`.
# The deploy workflow only has rights on the application namespace, so cluster-wide
# components (monitoring stack, namespace) are installed here.
set -euo pipefail

cd "$(dirname "$0")/../infra/terraform"
RG=$(terraform output -raw resource_group)
CLUSTER=$(terraform output -raw cluster_name)
cd - > /dev/null

echo "Getting credentials for $CLUSTER (Entra ID)"
az aks get-credentials -g "$RG" -n "$CLUSTER" --overwrite-existing
kubelogin convert-kubeconfig -l azurecli
kubectl get nodes -o wide

echo "Installing kube-prometheus-stack"
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts > /dev/null
helm repo update prometheus-community > /dev/null
helm upgrade --install kube-prometheus-stack prometheus-community/kube-prometheus-stack \
  --namespace monitoring --create-namespace --version 94.2.2 \
  -f "$(dirname "$0")/../monitoring/values-aks.yaml" --wait --timeout 15m

echo "Creating the application namespace"
kubectl create namespace donorlink --dry-run=client -o yaml | kubectl apply -f -
echo "Done. The deploy workflow creates the database secret and installs the chart."
