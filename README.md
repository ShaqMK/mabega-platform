# mabega-platform

Mabega Health's data platform as code: the sample repo for *Data Engineering, Sketched: Terraform & CI/CD*. The company and all its data are made up.

- `infra/` the platform as Terraform modules (also reads in OpenTofu)
- `infra/github/` the roles GitHub uses, with no stored key (Episode 6)
- `ep04_dont_delete/` protections for a bucket that holds data
- `contracts/`, `dags/`, `Dockerfile` what the claims promise, the nightly job for Airflow, and the box it runs in (Episode 7)
- `dbt/` four tables and 11 tests, made by DuckDB and read by Athena
- `by_hand/` Episode 0: the same platform by hand, with a clock and a checker
- `MEASUREMENTS.md` every number the videos use

- `.github/workflows/`, `ci/` what GitHub does (Episodes 5 and 6): checks and a plan on every pull request, then dev by itself, then production after a person approves

State and plan files never go in this repo. They can hold secrets.

## Follow along for free, with a pretend AWS

You need Python 3.10 or newer, and Terraform or OpenTofu.

```
pip install "moto[server]==5.2.7"
moto_server -p 5000
```

Leave that window open. In a second one, for Episode 1:

```
cd ep01_first_plan
copy ..\pretend\pretend_override.tf .        (Mac and Linux: cp ../pretend/pretend_override.tf .)
terraform init
terraform apply -var name=mabega-landing
```

The pretend AWS forgets everything when you close it. It isn't perfect: it loses a new bucket's tags, so the plan
straight after your first apply shows "1 to change". The real AWS doesn't do that.

Episode 2, a state in a bucket: first make the bucket, in `infra/bootstrap`, with the same override file and
`terraform apply -var suffix=demo1234`. Then copy `backend.tf.txt` to `backend.tf`, copy `pretend/backend_override.tf` next to it,
and change the bucket's name in that file to `mabega-state-demo1234`.

Episode 3, the whole platform: in `infra/environments/dev`, copy in all three files from `pretend/platform`. Then:

```
terraform init -backend-config=bucket=mabega-state-demo1234 -backend-config=key=dev/platform.tfstate
terraform apply -var suffix=demo1234 -var email=you@example.com -var with_budget=false
```

It can't make budgets, so you get 18 things, not 19. For production, do the same in `infra/environments/prod`, with `prod` in the key.

To use a real account instead, leave the override file out and sign in with `aws login`.

## If you copy this repo to your own GitHub

The workflows need an AWS account that has run `infra/bootstrap` and `infra/github`, and three settings under
Settings > Secrets and variables > Actions: `AWS_ACCOUNT_ID`, `STATE_SUFFIX` and `BUDGET_EMAIL`. None of them is a key. The checks work without AWS. The daily look for drift stays off until you add a variable `DRIFT_CHECK` with the value `on`.
