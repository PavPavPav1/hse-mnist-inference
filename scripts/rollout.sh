#!/usr/bin/env bash
set -euo pipefail
namespace="${1:-inference-hw}"
version="${2:-2}"
case "$version" in 1|2) ;; *) echo 'version must be 1 or 2' >&2; exit 1;; esac
case "$version" in
  1) image="ghcr.io/pavpavpav1/hse-mnist-inference:hw2-multi-v1@sha256:04cd01d6b479ac763638d70e9d9117fe1e7527f27775d8344a5005a3fa792a83" ;;
  2) image="ghcr.io/pavpavpav1/hse-mnist-inference:hw2-multi-v2@sha256:19a5b7f998704bb6926b831e7201f068d58ece7286ef390eb713880b0ad650d4" ;;
esac
kubectl -n "$namespace" set image deployment/inference inference="$image"
kubectl -n "$namespace" rollout status deployment/inference --timeout=300s
kubectl -n "$namespace" run "metadata-$RANDOM" --rm -i --restart=Never --image=python:3.12-slim -- python -c 'import urllib.request; print(urllib.request.urlopen("http://inference:8080/v2/models/mnist").read().decode())'
