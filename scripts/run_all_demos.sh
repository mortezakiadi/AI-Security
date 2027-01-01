#!/usr/bin/env bash
# Runs every project demo in order and stops at the first failure.
# After each demo it copies the new numbers into that project's README,
# and at the end it refreshes the project table in the root README.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
for demo in projects/*/demo/run_demo.py; do
  project="$(dirname "$(dirname "$demo")")"
  echo "=== $demo"
  .venv/bin/python "$demo"
  .venv/bin/python scripts/render_results.py "$project"
done
.venv/bin/python scripts/render_results.py --root
echo "all demos finished"
