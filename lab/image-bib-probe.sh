#!/usr/bin/env bash
# Why lab/image-iso.sh passes --force-repo: how the pinned bootc-image-builder finds the RPM repositories it
# builds an installer runtime (anaconda-iso) from, for a payload whose os-release says ID=tgos.
#
#   lab/image-bib-probe.sh [IMAGE]      -> evidence/M4/bib-repository-lookup.txt
#
# Read-only experiments (manifest generation only, nothing is built or booted). The ID_LIKE experiment uses
# throw-away copies of IMAGE whose os-release is edited; they are removed again and never leave the lab.
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
need podman
BIB=quay.io/centos-bootc/bootc-image-builder@sha256:851523884a476a8131415c07084bd73d8d7d9ed084e3d3faf210feda59b64332
IMAGE="${1:-localhost/tgos:dev}"
B="$LAB_ROOT/build"; W="$B/bib-probe"; rm -rf "$W"; mkdir -p "$W" "$B/bib-rpmmd"
OUTF="$REPO/evidence/M4/bib-repository-lookup.txt"
set +e +o pipefail   # an experiment recorder: failures are the data

manifest() {  # manifest IMAGE [extra podman args...] -> prints rc, size and the last error line
  local img="$1"; shift
  podman run --rm --privileged --pull=never --security-opt label=type:unconfined_t \
    -v /var/lib/containers/storage:/var/lib/containers/storage -v "$B/bib-rpmmd:/rpmmd" "$@" \
    "$BIB" --log-level debug manifest --type anaconda-iso --rootfs btrfs "$img" >"$W/m.json" 2>"$W/m.err"
  echo "  rc=$? manifest-bytes=$(stat -c %s "$W/m.json") $(grep -E 'error' "$W/m.err" | tail -1 | cut -c21-)"
  echo "  repository files loaded: $(grep -c 'Loaded repository configuration file' "$W/m.err"); fedora-45: $(grep -c 'configuration file: fedora-45.json' "$W/m.err"); tgos-45: $(grep -c 'configuration file: tgos-45.json' "$W/m.err")"
}

{
  echo "# bootc-image-builder repository lookup for the TGOS payload ($(date -u +%Y-%m-%dT%H:%M:%SZ), lab/image-bib-probe.sh)"
  echo "bib: $BIB"
  podman run --rm --entrypoint /bin/sh "$BIB" -c 'rpm -q osbuild image-builder 2>/dev/null'
  echo "payload: $IMAGE ($(podman image inspect "$IMAGE" --format '{{.Id}}'))"
  podman run --rm --network=none --entrypoint /bin/sh "$IMAGE" -c 'grep -E "^(ID|ID_LIKE|VERSION_ID)=" /usr/lib/os-release'

  echo; echo "## 1. anaconda-iso manifest for the TGOS payload as is"
  manifest "$IMAGE"

  echo; echo "## 2. a repository file tgos-45.json (= Fedora 45 metalinks + Fedora 45 key) in each directory the binary names"
  mkdir -p "$W/repos"; python3 - "$W/repos/tgos-45.json" <<'PY'
import json, sys
key = open("/usr/share/pki/rpm-gpg/RPM-GPG-KEY-fedora-45-primary").read()
repos = [{"name": n, "metalink": f"https://mirrors.fedoraproject.org/metalink?repo={r}&arch=x86_64", "gpgkey": key, "check_gpg": True}
         for n, r in (("fedora", "fedora-45"), ("updates", "updates-released-f45"))]
json.dump({"x86_64": repos}, open(sys.argv[1], "w"), indent=2)
PY
  for p in /etc/image-builder/repositories /usr/share/image-builder/repositories /etc/osbuild-composer/repositories /usr/share/osbuild-composer/repositories; do
    echo "- mounted at $p"; manifest "$IMAGE" -v "$W/repos:$p:ro"
  done

  echo; echo "## 3. hidden data/repository directory flags of the image-builder CLI"
  for fl in --force-repo-dir --force-data-dir --data-dir; do
    podman run --rm --privileged --pull=never --security-opt label=type:unconfined_t \
      -v /var/lib/containers/storage:/var/lib/containers/storage -v "$W/repos:/repos:ro" \
      "$BIB" manifest "$fl" /repos --type anaconda-iso "$IMAGE" 2>&1 | grep -E "error" | tail -1 | sed "s/^/  $fl: /"
  done

  echo; echo "## 4. does the lookup fall back to ID_LIKE? (throw-away copies with a different ID_LIKE; ID stays tgos)"
  for like in "fedora" "fedora bazzite" "bazzite fedora"; do
    tag="localhost/tgos-bibprobe:$(tr ' ' '-' <<<"$like")"
    printf 'FROM %s\nRUN sed -i "s/^ID_LIKE=.*/ID_LIKE=\\"%s\\"/" /usr/lib/os-release\n' "$IMAGE" "$like" >"$W/Containerfile"
    podman build -q -t "$tag" -f "$W/Containerfile" "$W" >/dev/null 2>&1 || { echo "  (build of $tag failed)"; continue; }
    echo "- ID_LIKE=\"$like\""; manifest "$tag"
    podman rmi -f "$tag" >/dev/null 2>&1
  done

  echo; echo "## 5. control: the same payload with os-release ID=fedora (throw-away copy, inspection only)"
  tag=localhost/tgos-bibprobe:id-fedora
  printf 'FROM %s\nRUN sed -i "s/^ID=.*/ID=fedora/" /usr/lib/os-release\n' "$IMAGE" >"$W/Containerfile"
  podman build -q -t "$tag" -f "$W/Containerfile" "$W" >/dev/null 2>&1 && { manifest "$tag"; podman rmi -f "$tag" >/dev/null 2>&1; }

  echo; echo "## 6. what remains: build --force-repo (manifest has no such flag)"
  podman run --rm --entrypoint /usr/bin/bootc-image-builder "$BIB" build --help 2>&1 | grep -E "force-repo|extra-repo"
  podman run --rm --entrypoint /usr/bin/bootc-image-builder "$BIB" manifest --help 2>&1 | grep -cE "force-repo" | sed 's/^/  manifest --help mentions force-repo: /'
  echo "  -> lab/image-iso.sh builds the ISOs with --force-repo <Fedora 45 release> --force-repo <Fedora 45 updates> and then"
  echo "     verifies every downloaded RPM against the Fedora 45 key (evidence/M4/installer-rpm-signatures.txt)."
} >"$OUTF" 2>&1
log "report: $OUTF"
