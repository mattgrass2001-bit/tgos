#!/usr/bin/env bash
# Does the id of a built image depend on the way its base came: from `podman pull` (as up to 0.1.7) or from checked_base (lab/bases.sh, skopeo with the rule)?
# A tiny image that Universal Blue signed takes the place of Bazzite; each way has a storage of its own, and the build has the options of lab/image-build.sh.
set -uo pipefail
REPO=${1:?}; T=$(mktemp -d /var/tmp/same-id.XXXXXX); REF=ghcr.io/ublue-os/config@sha256:b7464c991152399a40ff5ce8991b3456c3bc0622cdbe51ca247cac8671b103ca
ok=0; bad=0
fact() { if [[ "$2" == "$3" ]]; then echo "  ok    $1: $2"; ok=$((ok + 1)); else echo "  WRONG $1: $2 (expected $3)"; bad=$((bad + 1)); fi; }
for s in pull rule; do printf '[storage]\ndriver = "overlay"\ngraphroot = "%s"\nrunroot = "%s"\n' "$T/$s" "$T/run-$s" >"$T/$s.conf"; done
echo "# $(date -u +%Y-%m-%dT%H:%M:%SZ) $(podman --version), $(skopeo --version)"
source "$REPO/lab/bases.sh"
CONTAINERS_STORAGE_CONF=$T/pull.conf podman pull --quiet "$REF" >/dev/null || exit 1
CONTAINERS_STORAGE_CONF=$T/rule.conf checked_base "$REF" || exit 1
mkdir "$T/ctx"; echo hello >"$T/ctx/file"; find "$T/ctx" -exec touch -h -d @1796618635 {} +
printf 'ARG BASE_IMAGE\nFROM ${BASE_IMAGE}\nARG X=1\nLABEL a=b\nCOPY file /file\n' >"$T/ctx/Containerfile"
for s in pull rule; do
  export CONTAINERS_STORAGE_CONF=$T/$s.conf
  podman image inspect "$REF" --format '{{.Id}} {{.Digest}} tags={{.RepoTags}} names={{.RepoDigests}} {{.RootFS.Layers}}' >"$T/$s.base"
  podman build --pull=never --network=none --source-date-epoch 1796618635 --rewrite-timestamp --build-arg BASE_IMAGE="$REF" -t localhost/x "$T/ctx" >"$T/$s.log" 2>&1 || cat "$T/$s.log"
  podman image inspect localhost/x --format '{{.Id}}' >"$T/$s.id"
done
fact "the base in the storage" "$(cat "$T/rule.base")" "$(cat "$T/pull.base")"
fact "the image built on it" "$(cat "$T/rule.id")" "$(cat "$T/pull.id")"
echo "# the base also has a name with a tag: lab/image-build.sh takes the names away and brings the base in again"
podman tag "$REF" ghcr.io/ublue-os/config:stable; fact "tags" "$(podman image inspect "$REF" --format '{{len .RepoTags}}')" 1
podman untag "$REF"; checked_base "$REF"; fact "tags afterwards" "$(podman image inspect "$REF" --format '{{len .RepoTags}}')" 0
fact "the base in the storage" "$(podman image inspect "$REF" --format '{{.Id}} {{.Digest}} tags={{.RepoTags}} names={{.RepoDigests}} {{.RootFS.Layers}}')" "$(cat "$T/pull.base")"
echo "# the Containerfile of TGOS without the argument BASE_IMAGE (a podman build by hand, past lab/image-build.sh)"
mkdir "$T/tgos"; tar -C "$REPO" --exclude=__pycache__ -cf - image src data packaging | tar -C "$T/tgos" -xf -
out=$(podman build --pull=never --network=none -f "$T/tgos/image/Containerfile" "$T/tgos" 2>&1); rc=$?
tail -3 <<<"$out" | sed 's/^/  | /'; fact "podman build stops" "$([[ $rc != 0 ]] && echo yes)" yes; fact "because there is no base" "$(grep -ciE 'base name|BASE_IMAGE|no FROM|blank' <<<"$(tail -2 <<<"$out")")" 1
echo "facts: $ok ok, $bad wrong"; [[ $bad == 0 ]] && echo "RESULT: PASS" || echo "RESULT: FAIL"
echo "# left for the clean-up: $T"
