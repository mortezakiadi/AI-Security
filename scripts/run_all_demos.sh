#!/usr/bin/env bash
# Runs every project demo in order and stops at the first failure.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
for demo in projects/*/demo/run_demo.py; do
  echo "=== $demo"
  .venv/bin/python "$demo"
done
echo "all demos finished"
