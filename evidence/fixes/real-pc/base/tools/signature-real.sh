#!/usr/bin/env bash
# The signature check of lab/bases.sh against the real registry: what it lets in and what it refuses. signature-real.sh REPO FOLDER; runs in the lab container, leaves its files in FOLDER.
set -uo pipefail
REPO=${1:?}; T=${2:?}; mkdir -p "$T"
source "$REPO/lab/bases.sh"
ok=0; bad=0
fact() { if [[ "$2" == "$3" ]]; then echo "  ok    $1: $2"; ok=$((ok + 1)); else echo "  WRONG $1: $2 (expected $3)"; bad=$((bad + 1)); fi; }
state() { podman image inspect "$1" --format 'id {{.Id}} digest {{.Digest}} tags {{.RepoTags}} digests {{.RepoDigests}} layers {{len .RootFS.Layers}}' 2>&1 | head -1; }
echo "# $(date -u +%Y-%m-%dT%H:%M:%SZ) $(skopeo --version); $(podman --version)"
echo "key: $(sha256sum <"$UBLUE_KEY")"

echo; echo "## 1. both bases of 0.1.8 with the key in the repository"
for b in "$DESKTOP_BASE" "$NVIDIA_BASE"; do
  before=$(state "$b"); echo "$b"; echo "  before: $before"
  s=$(date +%s); checked_base "$b"; rc=$?; echo "  took $(( $(date +%s) - s )) s"
  fact "checked_base returns" "$rc" 0
  after=$(state "$b"); echo "  after:  $after"
  [[ "$before" != id* ]] || fact "the stored image is the same as before" "$([[ "$before" == "$after" ]] && echo yes || echo no)" yes
done

echo; echo "## 2. the same desktop base, but the key is another one (made now), with its own hash"
openssl ecparam -name prime256v1 -genkey -noout 2>/dev/null | openssl ec -pubout 2>/dev/null >"$T/other.pub"
( UBLUE_KEY=$T/other.pub; UBLUE_KEY_SHA256=$(sha256sum <"$T/other.pub" | cut -d' ' -f1); checked_base "$DESKTOP_BASE" ) >"$T/out" 2>&1; rc=$?
sed 's/^/  | /' "$T/out"; fact "checked_base returns" "$rc" 1; fact "the reason is the signature" "$(grep -c 'cryptographic signature verification failed' "$T/out")" 1

echo; echo "## 3. the key file is changed, the hash in lab/bases.sh is not"
( UBLUE_KEY=$T/other.pub; checked_base "$DESKTOP_BASE" ) >"$T/out" 2>&1; rc=$?
sed 's/^/  | /' "$T/out"; fact "checked_base returns" "$rc" 1

echo; echo "## 4. an object of the same repository that nobody signed (the one that holds the signature of the desktop base)"
hex=${DESKTOP_BASE##*:}; unsigned=$(skopeo inspect --raw "docker://ghcr.io/ublue-os/bazzite:sha256-$hex.sig" | sha256sum | cut -d' ' -f1)
checked_base "ghcr.io/ublue-os/bazzite@sha256:$unsigned" >"$T/out" 2>&1; rc=$?
sed 's/^/  | /' "$T/out"; fact "checked_base returns" "$rc" 1; fact "the reason is the missing signature" "$(grep -c 'no signature exists' "$T/out")" 1
podman image exists "ghcr.io/ublue-os/bazzite@sha256:$unsigned"; fact "podman image exists returns (1 = it is not in the storage)" "$?" 1

echo; echo "## 5. an image of somebody else"
other=$(podman image inspect registry.fedoraproject.org/fedora:45 --format '{{.Digest}}')
checked_base "registry.fedoraproject.org/fedora@$other" >"$T/out" 2>&1; rc=$?
sed 's/^/  | /' "$T/out"; fact "checked_base returns" "$rc" 1

echo; echo "## 6. a tag in the place of the digest"
checked_base ghcr.io/ublue-os/bazzite:stable >"$T/out" 2>&1; rc=$?
sed 's/^/  | /' "$T/out"; fact "checked_base returns" "$rc" 1

echo; echo "## 7. for comparison, the rule that a plain podman pull follows in the lab (lab/image-build.sh of 0.1.7 pulled the base like that)"
tr -d ' \n' </usr/share/containers/policy.json | cut -c1-200; echo

echo; echo "## 8. lab/image-build.sh itself, in a copy of the tree that names the foreign key"
mkdir -p "$T/tree"; tar -C "$REPO" --exclude=__pycache__ -cf - lab image src data packaging | tar -C "$T/tree" -xf -
cp "$T/other.pub" "$T/tree/lab/ublue-os.pub"; sed -i "s/^UBLUE_KEY_SHA256=.*/UBLUE_KEY_SHA256=$(sha256sum <"$T/other.pub" | cut -d' ' -f1)/" "$T/tree/lab/bases.sh"
LAB_ROOT=$T bash "$T/tree/lab/image-build.sh" --tag localhost/tgos:0.1.8-foreign --evidence "$T/ev" >"$T/out" 2>&1; rc=$?
sed 's/^/  | /' "$T/out"; fact "lab/image-build.sh returns" "$rc" 1; fact "it says that nothing is built" "$(grep -c 'nothing is built' "$T/out")" 1
fact "logs of a build" "$(ls "$T/build/logs" | wc -l)" 0; podman image exists localhost/tgos:0.1.8-foreign; fact "podman image exists returns (1 = no image was made)" "$?" 1
echo; echo "facts: $ok ok, $bad wrong"; [[ $bad == 0 ]] && echo "RESULT: PASS" || echo "RESULT: FAIL"
