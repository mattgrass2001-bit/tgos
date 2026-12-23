#!/usr/bin/env bash
# Keep one issue open as long as Bazzite has a newer base than this checkout, and close it when it has none (D-342). For .github/workflows/base-news.yml.
# Needs GITHUB_REPOSITORY, and `gh` with GH_TOKEN. Exit status 1: it could not be found out, so nothing is opened or closed.
set -euo pipefail
title="A newer Bazzite base is out"
rc=0
news=$(python3 -I "$(dirname "${BASH_SOURCE[0]}")/base-news.py") || rc=$?
echo "$news"
(( rc < 2 )) || exit 1
issues=repos/$GITHUB_REPOSITORY/issues
open=$(gh api "$issues?state=open&creator=github-actions%5Bbot%5D&per_page=100" --jq "[.[] | select(.title == \"$title\" and .pull_request == null) | .number] | first // empty")
if (( rc == 0 )); then
  [[ -z "$open" ]] || gh api -X PATCH "$issues/$open" -f state=closed -f state_reason=completed --jq '"closed: \(.html_url)"'
  exit
fi
body="$news

What \`python3 -I tools/base-news.py\` said about the branch \`dev\` today. \`python3 -I tools/new-base.py VERSION\` puts the new base under TGOS; the rest stands in docs/build-and-test.md, \"Changing the base\".
This issue is kept by a program (.github/workflows/base-news.yml). It closes by itself when \`dev\` is built on the newest base."
if [[ -n "$open" ]]; then
  gh api -X PATCH "$issues/$open" -f body="$body" --jq '"still open: \(.html_url)"'
else
  gh api -X POST "$issues" -f title="$title" -f body="$body" --jq '"opened: \(.html_url)"'
fi
