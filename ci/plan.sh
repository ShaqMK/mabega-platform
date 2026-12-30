#!/usr/bin/env bash
# Plans one environment and writes a short, safe summary. The plan itself is never printed or uploaded: it can hold secrets.
set -euo pipefail
env="$1"; dir="infra/environments/$env"; tf="${TF:-terraform}"; mkdir -p out
export TF_IN_AUTOMATION=1 TF_VAR_boundary="arn:aws:iam::${ACCOUNT}:policy/mabega-${env}-boundary"
quiet() { "$@" > out/log.txt 2>&1 || { grep -A12 "Error" out/log.txt || tail -20 out/log.txt; exit 1; }; }
quiet "$tf" -chdir="$dir" init -input=false -no-color -backend-config="bucket=mabega-state-${TF_VAR_suffix}" ${INIT_MORE:-}
quiet "$tf" -chdir="$dir" plan -input=false -no-color -lock=false -out=ci.tfplan
"$tf" -chdir="$dir" show -json ci.tfplan | python3 ci/plan_summary.py "$env"
