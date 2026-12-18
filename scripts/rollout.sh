#!/usr/bin/env bash
set -euo pipefail
namespace="${1:-inference-hw}"
version="${2:-2}"
case "$version" in 1|2) ;; *) echo 'version must be 1 or 2' >&2; exit 1;; esac
case "$version" in
  1) image="ghcr.io/pavpavpav1/hse-mnist-inference:hw2-v1@sha256:2d940e518676890353ed75fee5e9a13412886a295daf8e1c1675978c6e9664f9" ;;
  2) image="ghcr.io/pavpavpav1/hse-mnist-inference:hw2-v2@sha256:8be523496c481e7f822ef86f90c745ab9024379e165c9a6d8b1c97fc5059f379" ;;
esac
kubectl -n "$namespace" set image deployment/inference inference="$image"
kubectl -n "$namespace" rollout status deployment/inference --timeout=300s
kubectl -n "$namespace" run "metadata-$RANDOM" --rm -i --restart=Never --image=python:3.12-slim -- python -c 'import urllib.request; print(urllib.request.urlopen("http://inference:8080/v2/models/mnist").read().decode())'
