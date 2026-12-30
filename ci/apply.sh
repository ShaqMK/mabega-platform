#!/usr/bin/env bash
# Applies the plan that ci/plan.sh has just made. With a second argument, only if it matches the plan a person approved.
set -euo pipefail
env="$1"; now="$(cat "out/$env.fingerprint")"
if [ $# -gt 1 ] && [ "$2" != "$now" ]; then
  echo "The plan has changed since it was approved ($2, now $now). Nothing was applied. Run Deploy again."; exit 1
fi
"${TF:-terraform}" -chdir="infra/environments/$env" apply -input=false -no-color ci.tfplan | grep -E -A4 "complete!|Error" || { echo "The apply failed"; exit 1; }
