#!/usr/bin/env bash
# iso-check.sh TAG - run by .github/workflows/iso.yml on main (D-100). Joins the parts of the installer ISO that the release TAG on
# GitHub serves, in order, and computes their SHA-256 (GitHub refuses release files of 2 GiB or more, so the ISO is published in
# parts). It passes only when three values agree: that SHA-256, the file release/<iso>.sha256 of this checkout, and the release
# run's own record at the tag (evidence/M4/<version>/iso/artifacts.txt, entry iso-interactive). Then it writes the outputs name,
# sha256 and predicate (a JSON file) for the attestation step. It needs gh with GH_TOKEN and GITHUB_REPOSITORY. Exit codes: 0 all
# agree, 1 something differs or is missing, 2 wrong use.
set -euo pipefail
TAG=${1:-}
[[ $TAG =~ ^v([0-9]+\.[0-9]+\.[0-9]+)$ ]] || { echo "usage: iso-check.sh vX.Y.Z (got '$TAG')" >&2; exit 2; }
VER=${BASH_REMATCH[1]}
REPO=${GITHUB_REPOSITORY:?}
OUT=${GITHUB_OUTPUT:-/dev/null}
fail() { echo "::error::$*" >&2; exit 1; }

# 1. The checksum file of this checkout: exactly one for the version, "<64 hex>  <its own name without .sha256>".
shopt -s nullglob
sums=(release/tgos-*-tgos."$VER"-x86_64-installer.iso.sha256)
(( ${#sums[@]} == 1 )) || fail "release/ holds ${#sums[@]} checksum files of an installer ISO of $VER, not one"
read -r want name rest <"${sums[0]}" || true
[[ $want =~ ^[0-9a-f]{64}$ && $name == "$(basename "${sums[0]}" .sha256)" && -z ${rest:-} ]] || fail "${sums[0]} is not one line '<sha256>  <ISO name>'"

# 2. The release run's record at the tag, read through the API (no tag is checked out).
rec=$(gh api "repos/$REPO/contents/evidence/M4/$VER/iso/artifacts.txt?ref=refs/tags/$TAG" --jq .content | base64 -d |
  awk -v n="/$name" '{ sub(/\r$/, "") } $1 == "iso-interactive" { f = (substr($2, length($2) - length(n) + 1) == n); next } /^[^ ]/ { f = 0 } f && $1 == "sha256" && !done { print $2; done = 1 }') ||
  fail "no record of the release run at $TAG"
[[ $rec == "$want" ]] || fail "the release run recorded ${rec:-nothing} for $name at $TAG; ${sums[0]} says $want"

# 3. The parts that the release serves: NAME.part1 to NAME.partN, all of them, nothing skipped.
list=$(gh api "repos/$REPO/releases/tags/$TAG" --jq '.assets[].name') || fail "no release $TAG"
mapfile -t assets <<<"$list"
n=0
for a in "${assets[@]}"; do [[ $a =~ ^"$name.part"[1-9][0-9]*$ ]] && n=$((n + 1)); done
(( n > 0 )) || fail "the release $TAG has no parts of $name"
parts=()
for ((i = 1; i <= n; i++)); do
  found=0
  for a in "${assets[@]}"; do [[ $a == "$name.part$i" ]] && found=1; done
  (( found )) || fail "the release $TAG has $n parts of $name, but not $name.part$i"
  parts+=("$name.part$i")
done

# 4. Join them as GitHub serves them, in order, and compare.
got=$(for p in "${parts[@]}"; do gh release download "$TAG" --repo "$REPO" --pattern "$p" --output - || exit 1; done | sha256sum) ||
  fail "could not download the parts of $name"
got=${got%% *}
[[ $got == "$want" ]] || fail "the ${#parts[@]} parts of $name joined give $got, the recorded ISO is $want"

dir=${RUNNER_TEMP:-}
[[ -n $dir ]] || dir=$(mktemp -d) || fail "no folder for the predicate"
pred=$dir/iso-check.json
parts_json=$(printf '%s\n' "${parts[@]}" | jq -R . | jq -s .) || fail "jq failed"
jq -n --arg tag "$TAG" --arg name "$name" --arg sha "$got" --arg file "${sums[0]}" --arg rec "evidence/M4/$VER/iso/artifacts.txt" \
  --argjson parts "$parts_json" \
  '{tag: $tag, iso: $name, sha256: $sha, parts_joined_in_order: $parts,
    agrees_with: [($file + " on the branch that ran this check"), ($rec + " at " + $tag + " (the release run)")]}' >"$pred" ||
  fail "could not write $pred"
{ echo "name=$name"; echo "sha256=$got"; echo "predicate=$pred"; } >>"$OUT"
echo "$name: the ${#parts[@]} published parts joined give $got, the SHA-256 that the release run of $TAG recorded."
