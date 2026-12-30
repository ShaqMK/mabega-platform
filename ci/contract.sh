#!/usr/bin/env bash
# Compares the contract on this branch with the one on main. A change that breaks a reader fails.
set -euo pipefail
git show "${BASE:-origin/main}:contracts/claims.yaml" > /tmp/before.yaml 2>/dev/null || { echo "No contract on main yet"; exit 0; }
datacontract breaking /tmp/before.yaml contracts/claims.yaml
