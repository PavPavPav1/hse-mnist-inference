#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
namespace="${1:-inference-hw}"
kubectl auth can-i '*' '*' --all-namespaces | grep -qx yes
kubectl create namespace "$namespace" --dry-run=client -o yaml | kubectl apply -f -
kubectl -n "$namespace" apply -f k8s/configmap.yaml -f k8s/pvc.yaml -f k8s/job.yaml
kubectl -n "$namespace" wait --for=condition=complete job/model-download --timeout=600s
kubectl -n "$namespace" apply -f k8s/features.yaml -f k8s/deployment.yaml -f k8s/service.yaml -f k8s/hpa.yaml
kubectl -n "$namespace" rollout status deployment/inference --timeout=300s
