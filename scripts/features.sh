#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
namespace="${1:-inference-hw}"
kubectl -n "$namespace" apply -f k8s/optional/features.yaml
kubectl -n "$namespace" patch deployment inference --patch-file k8s/optional/features-patch.yaml
kubectl -n "$namespace" rollout status deployment/inference-features --timeout=180s
kubectl -n "$namespace" rollout status deployment/inference --timeout=180s
# Use the password from the Pod environment, without printing it.
kubectl -n "$namespace" exec deployment/inference-features -- sh -c 'REDISCLI_AUTH="$REDIS_PASSWORD" redis-cli SET mnist:demo:bias 0'
