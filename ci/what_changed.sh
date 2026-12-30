#!/usr/bin/env bash
# Prints which kinds of file are different from main:  infra=true  data=false  ...
set -euo pipefail
files="$(git diff --name-only "$1"...HEAD)"
say() { if grep -qE "$2" <<< "$files"; then echo "$1=true"; else echo "$1=false"; fi; }
say infra '^(infra/|ci/(plan|validate|apply)|\.checkov\.yaml|\.github/)'
say data '^(dbt/|ci/data_diff)'
say contract '^(contracts/|ci/contract)'
say dag '^(dags/|ci/check_dags)'
say image '^(Dockerfile|\.dockerignore|dbt/)'
