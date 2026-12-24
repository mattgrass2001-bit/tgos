#!/usr/bin/env bash
# Keep one issue open as long as a launcher writes its log in another way than TGOS reads it, and close it when TGOS reads it again (D-407). For .github/workflows/launcher-news.yml.
# Needs GITHUB_REPOSITORY, and `gh` with GH_TOKEN. Exit status 1: it could not be found out, so nothing is opened or closed.
set -euo pipefail
title="A launcher writes its log in a new way"
rc=0
news=$(python3 -I "$(dirname "${BASH_SOURCE[0]}")/launcher-news.py") || rc=$?
echo "$news"
case $rc-$news in 0-*"reads its log"*|1-*"its log has changed"*) ;; *) exit 1 ;; esac          # python also ends with 1 when the program itself is broken
issues=repos/$GITHUB_REPOSITORY/issues
open=$(gh api "$issues?state=open&creator=github-actions%5Bbot%5D&per_page=100" --jq "[.[] | select(.title == \"$title\") | .number] | first // empty")
if (( rc == 0 )); then
  [[ -z "$open" ]] || gh api -X PATCH "$issues/$open" -f state=closed -f state_reason=completed --jq '"closed: \(.html_url)"'
  exit
fi
body="\`\`\`text
$news
\`\`\`

What \`python3 -I tools/launcher-news.py\` said about the branch \`dev\` today. Until \`src/tgos/gamelogs.py\` reads the new form, \`tgos why\` goes by the system's own records for games from Steam, and knows only recorded crashes of games from Epic's launcher and from Heroic (docs/decisions.md, D-406).
This issue is kept by a program (.github/workflows/launcher-news.yml). It closes by itself when \`dev\` reads all the logs again."
if [[ -n "$open" ]]; then
  gh api -X PATCH "$issues/$open" -f body="$body" --jq '"still open: \(.html_url)"'
else
  gh api -X POST "$issues" -f title="$title" -f body="$body" --jq '"opened: \(.html_url)"'
fi
