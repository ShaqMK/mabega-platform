#!/usr/bin/env bash
# If a plan isn't empty, somebody or something changed AWS outside the code: open an issue. If all is well, close it.
set -euo pipefail
title="AWS is different from the code"
open="$(gh issue list --repo "$GITHUB_REPOSITORY" --state open --json number,title --jq ".[] | select(.title == \"$title\") | .number" | head -1)"
if [ "$(cat out/dev.changes)$(cat out/prod.changes)" = "00" ]; then
  echo "No drift"; [ -z "$open" ] || gh issue close "$open" --repo "$GITHUB_REPOSITORY" --comment "AWS and the code are the same again."
elif [ -n "$open" ]; then echo "Drift, still there"; gh issue comment "$open" --repo "$GITHUB_REPOSITORY" --body-file out/summary.md
else echo "Drift found"; { echo "Somebody changed something by hand. This is what a deploy would do to put it back:"; echo; cat out/summary.md; } > /tmp/issue.md; gh issue create --repo "$GITHUB_REPOSITORY" --title "$title" --body-file /tmp/issue.md; fi
