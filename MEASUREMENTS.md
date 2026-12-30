# Measurements

| What | Result | Where and when |
|---|---|---|
| The platform built by hand | 47 min 34 s (building 35:51, repairing 11:42) | Real AWS, eu-north-1, 2026-12-29. One person, new to the console, notes with clicks |
| Facts wrong at the first check | 3 of 47 | The same run. 4 checks until all were right |
| Loading and testing October | 69.5 s, 11 of 11 dbt tests, 4 of 4 Athena answers | The same run, Windows 11 PC |
| Terraform 1.17.3, a smaller set of 8 things | 14.1 s to apply | Real AWS, 2026-12-28. Not the same platform |
| Drift noticed | 16.8 s for one plan | Real AWS, 2026-12-28 |

## Episodes 1 to 3 (real AWS, eu-north-1, Terraform 1.17.3, Windows 11 PC, 2026-12-29)

| Ep | What | Result |
|---|---|---|
| 1 | First plan, first apply, destroy (one bucket) | 7.5 s, 13.2 s, 15.3 s |
| 1 | The same apply again | 0 added, 0 changed, 0 destroyed |
| 1 | A new tag / a new name | 1 to change / 1 to add and 1 to destroy ("forces replacement") |
| 1 | A saved plan, after another change | Refused: "Saved plan is stale" |
| 1 | A name somebody else has ("logs") | Plan: 1 to add. Apply: 409 BucketAlreadyExists |
| 2 | The state for 2 things | 126 lines. The password is hidden on the screen, and plain text in the file |
| 2 | The state is lost | Plan: 2 to add. Apply: BucketAlreadyOwnedByYou |
| 2 | Import | 1 to import, then "No changes" |
| 2 | Two applies at once | One finished, one refused by the lock |
| 2 | A computer that died while holding the lock | The next plan was refused, until force-unlock |
| 2 | The shared state deleted, and brought back from its old version | 4 s, then "No changes" |
| 3 | Dev, then production, from the same modules | 19 things each, 75.1 s and 81.9 s |
| 3 | Dev, checked with the build by hand's 47 facts | 47 of 47 |
| 3 | Destroy dev | 19 destroyed in 23.6 s. Production: "No changes", its file still there |
| 3 | One state for both, switched to production | **Pretend AWS only** (OpenTofu, moto, no budget): 18 to add, 18 to destroy. The real run failed on a download |

## Episode 4, and the permission test (real AWS, eu-north-1, Terraform 1.17.3, Windows 11 PC, 2026-12-30)

| Ep | What | Result |
|---|---|---|
| 3 | One state for both, switched to production | **19 to add, 19 to destroy** (planned only). Replaces the pretend AWS number above |
| 4 | October's 713 files up, then copied to a second bucket | 19 s, 20 s |
| 4 | One day (23 files) deleted, then brought back from old versions | 54 s, the same as the copy |
| 4 | The module removed, `force_destroy` false | Plan: 2 to destroy. Apply: BucketNotEmpty. 713 files left, but versioning was Suspended |
| 4 | The module removed, `force_destroy` true | Plan: 2 to destroy. Apply: 2 destroyed in 17.5 s. 714 files and every version gone, with the bucket |
| 4 | `prevent_destroy`: destroy / rename / the whole block removed | Refused / refused / **not protected**, 2 to destroy |
| 4 | A bucket policy that denies deleting | Refused, for Terraform and for the AWS CLI as an administrator. 713 files, versioning still on |
| 4 | A `removed` block with `destroy = false` | 0 to destroy. Out of the state, 713 files still there |
| 4 | Built again from code, then filled from the copy | 16 s and 0 files, then 23 s and 713 files. The 1 file that came after the copy is lost |
| 4 | A table removed from the code, then put back | 1 to destroy. The file in the bucket stayed |
| 6 | Dev / production, each built by its own role | 19 things in 85.2 s / 77.0 s. Dev: 47 of 47 facts |
| 6 | A plan by the role that can only read | 14.4 s, "No changes" |
| 6 | Things the three roles shouldn't do | 15 of 15 refused (plan 4, dev 7, production 4) |

## Episodes 5 and 6 (GitHub Actions and real AWS, 2026-12-30)

| Ep | What | Result |
|---|---|---|
| 5 | The first deploy, from nothing | Dev 19 things, job 89 s. Production 19 things, job 97 s. 270 s in all, with 40 s waiting for approval |
| 5 | Dev, built by GitHub, checked | 47 of 47 facts |
| 5 | A push straight to main | Refused (GH013) |
| 5 | A pull request with a typing mistake | Checks failed in 25 s. The plan never started |
| 5 | Repaired | Checks 71 s, OpenTofu 29 s, plan 57 s. Comment: 1 to change in dev, 1 in production |
| 5 | Merged | Dev 38 s, plan 29 s, waited 422 s for a person, production 39 s |
| 5 | A tidy-up that removes a table | All checks green. Comment: 1 to destroy, with a warning. Closed, nothing deleted |
| 5 | Checkov 3.4.20 on `infra/` | 20 findings with every check on. The 7 checks we chose all pass (22 passes) |
| 5 | The plan changed after approval | Refused. Tested on the pretend AWS only, not on GitHub |
| 6 | GitHub's token | Good for 5 minutes. Names the repo with its number: `repo:OWNER@ID/REPO@ID:...` |
| 6 | A job on main | Opens the plan role and the dev role. Production's is refused |
| 6 | The same job on a branch | All three refused |
| 6 | Long-lived AWS keys | 0. Secrets in GitHub: 3, and none is a key |
