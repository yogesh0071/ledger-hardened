#!/usr/bin/env bash
# Sets up a full local environment: kind cluster, ingress-nginx, Kyverno,
# Sealed Secrets. Idempotent-ish — safe to re-run.
set -euo pipefail

CLUSTER_NAME="ledger-demo"

echo "== 1. Create kind cluster (if it doesn't exist) =="
if ! kind get clusters | grep -q "^${CLUSTER_NAME}$"; then
  kind create cluster --name "${CLUSTER_NAME}" --config scripts/kind-config.yaml
else
  echo "cluster ${CLUSTER_NAME} already exists, skipping"
fi
kubectl cluster-info --context "kind-${CLUSTER_NAME}"

echo "== 2. Install ingress-nginx (kind-specific manifest) =="
kubectl apply -f https://raw.githubusercontent.com/kubernetes/ingress-nginx/main/deploy/static/provider/kind/deploy.yaml
kubectl wait --namespace ingress-nginx \
  --for=condition=ready pod \
  --selector=app.kubernetes.io/component=controller \
  --timeout=120s

echo "== 3. Install Kyverno =="
helm repo add kyverno https://kyverno.github.io/kyverno/ 2>/dev/null || true
helm repo update
helm upgrade --install kyverno kyverno/kyverno -n kyverno --create-namespace --wait

echo "== 4. Install Sealed Secrets controller =="
helm repo add sealed-secrets https://bitnami-labs.github.io/sealed-secrets 2>/dev/null || true
helm repo update
helm upgrade --install sealed-secrets sealed-secrets/sealed-secrets -n kube-system --wait

echo "== 5. Build and load the application image into kind =="
docker build -t ledger-api:hardened app/
kind load docker-image ledger-api:hardened --name "${CLUSTER_NAME}"

echo "== Done. Next: apply deploy/base manifests, seal your secret, then deploy/policies. =="
echo "See README.md for the exact order."
