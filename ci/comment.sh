#!/usr/bin/env bash
# Writes one comment per topic on the pull request, and updates it next time.   comment.sh TOPIC FILE
set -euo pipefail
mark="<!-- mabega:$1 -->"; { echo "$mark"; cat "$2"; } > /tmp/body.md
id="$(gh api "repos/$GITHUB_REPOSITORY/issues/$PR/comments" --paginate --jq ".[] | select(.body | startswith(\"$mark\")) | .id" | head -1)"
if [ -n "$id" ]; then gh api -X PATCH "repos/$GITHUB_REPOSITORY/issues/comments/$id" -F body=@/tmp/body.md --silent
else gh api "repos/$GITHUB_REPOSITORY/issues/$PR/comments" -F body=@/tmp/body.md --silent; fi
