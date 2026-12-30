#!/usr/bin/env bash
# Keep one issue open as long as tools/base-news.py has news about the base of this checkout (its exit status 1), and close it when it has none (0) (D-342). For .github/workflows/base-news.yml.
# It has none when Bazzite's `stable` names the base. Since D-619 it also has none when the base is a build of Bazzite's `testing` branch and `stable` names an image that is not newer: then the
# issue closes although `dev` is not built on the image that it named. With such a base nothing is opened and no comment is written for a newer build of `testing`, or for a `stable` that goes
# back to an image older than the base (KI-776).
# GitHub sends a message when an issue is opened or gets a comment, and none when its text changes. So an image that the text did not name yet also gets a comment.
# Needs GITHUB_REPOSITORY, and `gh` with GH_TOKEN. Exit status 1: it could not be found out, so nothing is opened or closed.
set -euo pipefail
title="Bazzite has another stable image than the base of dev"
rc=0
news=$(python3 -I "$(dirname "${BASH_SOURCE[0]}")/base-news.py") || rc=$?
echo "$news"
(( rc < 2 )) && [[ -n "$news" ]] || exit 1          # python also ends with 1 when the program itself is broken
issues=repos/$GITHUB_REPOSITORY/issues
open=$(gh api "$issues?state=open&creator=github-actions%5Bbot%5D&per_page=100" --jq "[.[] | select(.title == \"$title\") | .number] | first // empty")
if (( rc == 0 )); then
  [[ -z "$open" ]] || gh api -X PATCH "$issues/$open" -f state=closed -f state_reason=completed --jq '"closed: \(.html_url)"'
  exit
fi
body="\`\`\`text
$news
\`\`\`

What \`python3 -I tools/base-news.py\` said about the branch \`dev\` today. \`python3 -I tools/new-base.py VERSION\` puts a newer base under TGOS; the rest stands in docs/build-and-test.md, \"Changing the base\".
This issue is kept by a program (.github/workflows/base-news.yml). It closes by itself when \`dev\` is built on the image that \`stable\` names, or on a build of Bazzite's \`testing\` branch that is not older than that image."
if [[ -n "$open" ]]; then
  before=$(gh api "$issues/$open" --jq '.body // ""')
  another=$(grep -oE 'sha256:[0-9a-f]{64}' <<<"$news" | while read -r digest; do [[ "$before" == *"$digest"* ]] || echo "$digest"; done)          # the digests only: the ages in the text change every day
  [[ -z "$another" ]] || gh api -X POST "$issues/$open/comments" -f body="Bazzite's \`stable\` is another image than the last time:

\`\`\`text
$news
\`\`\`" --jq '"commented: \(.html_url)"'                              # first, so that a failure in between only repeats it
  gh api -X PATCH "$issues/$open" -f body="$body" --jq '"still open: \(.html_url)"'
else
  gh api -X POST "$issues" -f title="$title" -f body="$body" --jq '"opened: \(.html_url)"'
fi
