#!/usr/bin/env bash
set -euo pipefail
namespace="${1:-inference-hw}"
version="${2:-2}"
case "$version" in 1|2) ;; *) echo 'version must be 1 or 2' >&2; exit 1;; esac
kubectl -n "$namespace" set image deployment/inference inference="ghcr.io/pavpavpav1/hse-mnist-inference:hw2-v$version"
kubectl -n "$namespace" rollout status deployment/inference --timeout=300s
kubectl -n "$namespace" run "metadata-$RANDOM" --rm -i --restart=Never --image=python:3.12-slim -- python -c 'import urllib.request; print(urllib.request.urlopen("http://inference:8080/v2/models/mnist").read().decode())'
