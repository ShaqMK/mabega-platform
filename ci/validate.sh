#!/usr/bin/env bash
# Reads the code of every folder that can be applied, and looks for mistakes. Needs no cloud.
set -euo pipefail
for d in bootstrap github environments/dev environments/prod; do
  echo "== $d"
  "$1" -chdir="infra/$d" init -backend=false -input=false -no-color > /tmp/init.log 2>&1 || { cat /tmp/init.log; exit 1; }
  "$1" -chdir="infra/$d" validate -no-color
done
