#!/usr/bin/env bash
# The scripts that sign and publish on GitHub (.github/scripts/*-in-container.sh), run for real against a throw-away registry (VIRTUAL lab; GitHub is not involved).
#
#   lab/github-scripts-test.sh [--scripts DIR] [--out FILE]
#
#   --scripts DIR   the scripts to test (default: .github/scripts of this working tree)
#   --out FILE      evidence file (default: evidence/M4/VERSION/github-scripts.txt)
#
# The unit tests give these scripts a stand-in for skopeo, and a stand-in cannot know what the real skopeo refuses: the first real run on GitHub signed the images and
# then failed in its own check ("Pushing signatures for OCI images is not supported", 2026-12-09). Here the scripts run as on GitHub, in a container of the pinned
# tools image with its real skopeo, against a registry of their own on 127.0.0.1:5077, with tiny test images and keys that are made for this test and deleted after it.
# Judged: the tested digest is signed under its version and accepted like a PC would accept it; a wrong key, a key that the version before does not know, an image
# that is not the tested one, and a private or missing package are refused; "stable" moves only after the checks; the developer step writes only to names ending in
# -dev. Every "+++ ok" or "+++ FAILED" line is one judged fact.
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
need podman skopeo python3
SCRIPTS="$REPO/.github/scripts"; OUT=""
while [[ $# -gt 0 ]]; do
  case "$1" in
    --scripts) SCRIPTS="${2:?}"; shift 2 ;;
    --out) OUT="${2:?}"; shift 2 ;;
    -h|--help) sed -n '2,15p' "$0"; exit 0 ;;
    *) die "unknown option $1" ;;
  esac
done
VER=$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$REPO/src/tgos/__init__.py")
OUT="${OUT:-$REPO/evidence/M4/$VER/github-scripts.txt}"
source "$REPO/lab/bases.sh"
TOOLS="$DESKTOP_BASE"
podman image exists "$TOOLS" || die "the tools image $TOOLS is not in the lab's storage (lab/image-build.sh loads it)"
REG=127.0.0.1:5077; NAME=tgos-ghtest-registry; OWNER=somebody
T=$(mktemp -d "$LAB_ROOT/build/ghtest.XXXXXX")
cleanup() { podman rm -f "$NAME" >/dev/null 2>&1 || true; podman rmi -f localhost/ghtest:a localhost/ghtest:b localhost/ghtest:c localhost/ghtest:d >/dev/null 2>&1 || true; rm -rf "$T"; }
trap cleanup EXIT
mkdir -p "$T/oci" "$T/ctx" "$(dirname "$OUT")"
printf '[[registry]]\nlocation = "%s"\ninsecure = true\n' "$REG" >"$T/registries.conf"

ok() { echo "+++ ok: $*"; }
bad() { echo "+++ FAILED: $*"; }
inspect() { skopeo inspect --tls-verify=false --no-tags --format '{{.Digest}}' "docker://$REG/$OWNER/$1" 2>/dev/null || echo none; }
tags() { curl -fs "http://$REG/v2/$OWNER/$1/tags/list" | python3 -I -c 'import json, sys; print(" ".join(sorted(json.load(sys.stdin).get("tags") or [])))' 2>/dev/null || echo "(no such repository)"; }
key() {  # key NAME: a sigstore key pair made for this test; NAME.secret has the form of the GitHub secret (first line: passphrase, then the private key)
  head -c 24 /dev/urandom | base64 >"$T/$1.pass"
  skopeo generate-sigstore-key --output-prefix "$T/$1" --passphrase-file "$T/$1.pass" >/dev/null
  { cat "$T/$1.pass"; cat "$T/$1.private"; } >"$T/$1.secret"
}
pub() { local out="[" sep="" k; for k in "$@"; do out+="$sep\"$(base64 -w0 "$T/$k.pub")\""; sep=","; done; echo "$out]"; }
image() {  # image TAG VERSION: a tiny image with the label that the scripts read
  echo "test image $1" >"$T/ctx/f"
  printf 'FROM scratch\nLABEL io.tgos.version=%s\nCOPY f /f\n' "$2" | podman build -q --network=none -t "localhost/ghtest:$1" -f - "$T/ctx" >/dev/null
}
upload() { skopeo copy --quiet --dest-tls-verify=false "containers-storage:localhost/ghtest:$1" "docker://$REG/$OWNER/$2"; }
tools() {  # tools SCRIPT [NAME=VALUE ...]: run SCRIPT as .github/scripts/common.sh's box() does on GitHub; the output goes to $T/out, the status to $rc
  local script="$1" e envs=(); shift
  for e in "$@"; do envs+=(-e "$e"); done
  rc=0
  podman run --rm --network=host "${envs[@]}" -e REGISTRY="$REG" -e OWNER="$OWNER" -e TOKEN=none -e SIGNING_KEY \
    -v "$SCRIPTS/registry.sh:/registry.sh:ro" -v "$SCRIPTS/$script:/run.sh:ro" -v "$T/oci:/oci" -v "$T/registries.conf:/etc/containers/registries.conf.d/99-ghtest.conf:ro" \
    --tmpfs /keys:mode=0700 --entrypoint bash "$TOOLS" /run.sh >"$T/out" 2>&1 || rc=$?
  sed 's/^/    | /' "$T/out"
}
expect_rc() { if [[ $rc == "$1" ]]; then ok "$2 (status $rc)"; elif [[ $1 == fail && $rc != 0 ]]; then ok "$2 (status $rc)"; else bad "$2 (status $rc)"; fi; }
expect_out() { if grep -qE -- "$1" "$T/out"; then ok "$2"; else bad "$2 (the output has no '$1')"; fi; }
expect_eq() { if [[ "$1" == "$2" ]]; then ok "$3"; else bad "$3 ('$1' is not '$2')"; fi; }
as_pc() {  # as_pc KEYS NAME:TAG: load the image like a PC with these keys, with the rule of the image (the real skopeo of this lab, an anonymous read)
  printf '{"default":[{"type":"reject"}],"transports":{"docker":{"%s/%s":[{"type":"sigstoreSigned","keyDatas":%s,"signedIdentity":{"type":"matchRepository"}}]}}}' "$REG" "$OWNER" "$1" >"$T/pc-policy.json"
  mkdir -p "$T/rd"; printf 'docker:\n  %s/%s:\n    use-sigstore-attachments: true\n' "$REG" "$OWNER" >"$T/rd/t.yaml"
  rm -rf "$T/pc"; skopeo --policy "$T/pc-policy.json" --registries.d "$T/rd" copy --quiet --src-tls-verify=false --src-no-creds "docker://$REG/$OWNER/$2" "dir:$T/pc" >"$T/pc.out" 2>&1
}

{
echo "# The signing and publishing scripts of $SCRIPTS with the real skopeo of the tools image, against a throw-away registry, $(date -Is)"
echo "# lab/github-scripts-test.sh; VIRTUAL lab, no GitHub; tools image $TOOLS"
podman run -d --rm --name "$NAME" -p "$REG:5000" docker.io/library/registry:2 >/dev/null
for _ in $(seq 40); do curl -fs "http://$REG/v2/" >/dev/null && break; sleep 0.25; done
curl -fs "http://$REG/v2/" >/dev/null || die "the test registry did not start"
key main; key spare; key other
image a 0.1.7; image b 0.1.7; image c 0.1.8
upload a tgos:build-77; upload b tgos-nvidia:build-77
DA=$(inspect tgos:build-77); DB=$(inspect tgos-nvidia:build-77)
NOW=$(pub main spare)

echo; echo "=================== sign: the first version (no version before it)"
export SIGNING_KEY; SIGNING_KEY=$(cat "$T/main.secret")
tools sign-in-container.sh RUN=77 VER=0.1.7 "D_tgos=$DA" "D_nvidia=$DB" "KEYS_NOW=$NOW" BEFORE= KEYS_BEFORE=
expect_rc 0 "the signing step"
expect_eq "$(inspect tgos:0.1.7)" "$DA" "tgos:0.1.7 is the tested digest"; expect_eq "$(inspect tgos-nvidia:0.1.7)" "$DB" "tgos-nvidia:0.1.7 is the tested digest"
expect_out "tgos:0\.1\.7 is accepted by a PC with 0\.1\.7" "its own check accepts the signature"; expect_out "tgos-nvidia:0\.1\.7 is refused with another key" "and refuses another key, for both images"
expect_eq "$(tags tgos | tr ' ' '\n' | grep -c '\.sig$')" 1 "one signature is stored next to the image"
if as_pc "$NOW" tgos:0.1.7; then ok "a PC with the keys of this version loads tgos:0.1.7"; else bad "a PC with the keys of this version refuses tgos:0.1.7: $(tail -1 "$T/pc.out")"; fi
if as_pc "$(pub spare)" tgos:0.1.7; then bad "a PC that knows only the spare key accepts an image signed with the main key"; else ok "a PC that knows only the spare key refuses it: $(tail -1 "$T/pc.out" | cut -c1-90)"; fi
if as_pc "$NOW" tgos:build-77; then ok "(the unsigned upload has the same digest, so the same signature counts for it)"; else bad "the upload tag is refused although its digest is signed: $(tail -1 "$T/pc.out")"; fi
expect_eq "$(tags tgos | tr ' ' '\n' | grep -c '^stable$')" 0 "signing moved no stable"

echo; echo "=================== sign: with a version before it whose keys are the same"
tools sign-in-container.sh RUN=77 VER=0.1.7 "D_tgos=$DA" "D_nvidia=$DB" "KEYS_NOW=$NOW" BEFORE=0.1.6 "KEYS_BEFORE=$NOW"
expect_rc 0 "the signing step"; expect_out "is accepted by a PC with 0\.1\.6" "it checks like a PC with the version before"

echo; echo "=================== sign: refusals"
tools sign-in-container.sh RUN=77 VER=0.1.7 "D_tgos=$DA" "D_nvidia=$DB" "KEYS_NOW=$NOW" BEFORE=0.1.6 "KEYS_BEFORE=$(pub other)"
expect_rc fail "a key that the version before does not know"; expect_out "refused by every PC that runs 0\.1\.6" "and it says why"
# (an image that nobody has signed yet: a digest that once got a valid signature keeps it, whatever is signed on top)
image d 0.1.9; upload d tgos:build-80; upload d tgos-nvidia:build-80; DD=$(inspect tgos:build-80)
SIGNING_KEY=$(cat "$T/other.secret")
tools sign-in-container.sh RUN=80 VER=0.1.9 "D_tgos=$DD" "D_nvidia=$DD" "KEYS_NOW=$NOW" BEFORE= KEYS_BEFORE=
expect_rc fail "a secret that is none of the keys in the image"; expect_out "refused by the keys that this version ships" "and it says why"
if as_pc "$NOW" tgos:0.1.9; then bad "a PC accepts the image that was signed with the wrong key"; else ok "no PC accepts what the wrong key signed: $(tail -1 "$T/pc.out" | cut -c1-90)"; fi
SIGNING_KEY=$(cat "$T/main.secret")
tools sign-in-container.sh RUN=77 VER=0.1.8 "D_tgos=$DB" "D_nvidia=$DB" "KEYS_NOW=$NOW" BEFORE= KEYS_BEFORE=
expect_rc fail "an upload that is not the tested digest"; expect_out "the uploaded image is not the tested one" "and it says why"
expect_eq "$(inspect tgos:0.1.8)" none "nothing was published as 0.1.8"

echo; echo "=================== stable: give 0.1.7 to all PCs"
KEYS=$(python3 -I -c 'import json, sys; print(json.dumps({"0.1.7": json.loads(sys.argv[1]), "0.1.8": json.loads(sys.argv[1])}))' "$NOW")
tools stable-in-container.sh VERSION=0.1.7 "D_tgos=$DA" "D_nvidia=$DB" "KEYS=$KEYS"
expect_rc 0 "the step that moves stable"
expect_eq "$(inspect tgos:stable)" "$DA" "tgos:stable is 0.1.7"; expect_eq "$(inspect tgos-nvidia:stable)" "$DB" "tgos-nvidia:stable is 0.1.7"
if as_pc "$NOW" tgos:stable; then ok "a PC loads tgos:stable"; else bad "a PC refuses tgos:stable: $(tail -1 "$T/pc.out")"; fi
tools stable-in-container.sh VERSION=0.1.7 "D_tgos=$DA" "D_nvidia=$DB" "KEYS=$KEYS"
expect_rc 0 "the same again, now that stable exists"; expect_out "0\.1\.7 -> 0\.1\.7 is possible" "it checks with the keys of the version that is on stable now"
tools stable-in-container.sh VERSION=0.1.8 "D_tgos=$DA" "D_nvidia=$DB" "KEYS=$KEYS"
expect_rc fail "a version that was never published"; expect_eq "$(inspect tgos:stable)" "$DA" "and stable stays where it was"
tools stable-in-container.sh VERSION=0.1.7 "D_tgos=$DB" "D_nvidia=$DB" "KEYS=$KEYS"
expect_rc fail "a published version that is not the tested digest"; expect_out "is not the tested image" "and it says why"

if [[ -f "$SCRIPTS/dev-in-container.sh" ]]; then
  echo; echo "=================== dev: the developer build"
  upload c tgos-dev:build-78; upload c tgos-nvidia-dev:build-78
  DC=$(inspect tgos-dev:build-78); before="$(tags tgos) / $(tags tgos-nvidia)"
  tools dev-in-container.sh RUN=78 COMMIT=g0123abc "KEYS_NOW=$NOW"
  expect_rc 0 "the developer step"
  expect_eq "$(inspect tgos-dev:latest)" "$DC" "tgos-dev:latest is the uploaded build"; expect_eq "$(inspect tgos-dev:g0123abc)" "$DC" "and so is tgos-dev:g0123abc"
  expect_eq "$(inspect tgos-nvidia-dev:latest)" "$DC" "tgos-nvidia-dev:latest too"
  expect_eq "$(tags tgos) / $(tags tgos-nvidia)" "$before" "nothing changed under the names of the tested versions"
  if as_pc "$NOW" tgos-dev:latest; then ok "a PC loads tgos-dev:latest"; else bad "a PC refuses tgos-dev:latest: $(tail -1 "$T/pc.out")"; fi
  # with its signature (registries.d makes skopeo copy the attachment too), so that only the name in the signature is wrong
  skopeo --registries.d "$T/rd" copy --quiet --src-tls-verify=false --dest-tls-verify=false --preserve-digests "docker://$REG/$OWNER/tgos-dev:latest" "docker://$REG/$OWNER/tgos:fake" >/dev/null 2>&1     || bad "the copy of the developer build to tgos:fake did not work"
  expect_eq "$(tags tgos | tr ' ' '
' | grep -c "^sha256-${DC#sha256:}\.sig$")" 1 "its signature was copied along"
  if as_pc "$NOW" tgos:fake; then bad "a developer build that is copied to the address of the tested versions is ACCEPTED there"
  else ok "a developer build copied to the address of the tested versions is refused there: $(tail -1 "$T/pc.out" | cut -c1-110)"; fi
  tools dev-in-container.sh RUN=79 COMMIT=g0123abc "KEYS_NOW=$NOW"
  expect_rc fail "a run whose upload is missing"
fi
} >"$OUT.new" 2>&1
okn=$(grep -c '^+++ ok' "$OUT.new" || true); failed=$(grep -c '^+++ FAILED' "$OUT.new" || true)
grep '^+++ FAILED' "$OUT.new" | cut -c1-300 || true
min=39; [[ -f "$SCRIPTS/dev-in-container.sh" ]] || min=30
if (( failed == 0 && okn >= min )); then echo "RESULT: PASS ($okn facts)" | tee -a "$OUT.new"; res=0; else echo "RESULT: FAIL ($failed facts failed, $okn passed, at least $min expected)" | tee -a "$OUT.new"; res=1; fi
mv "$OUT.new" "$OUT"
exit "$res"
