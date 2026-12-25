#!/usr/bin/env bash
# Build the TGOS OS image (milestone M4) in the lab: localhost/tgos:dev (rootful podman storage, so
# bootc-image-builder can read it from /var/lib/containers/storage).
#
#   lab/image-build.sh [--tag TAG] [--build-id ID] [--no-cache] [--evidence DIR] [--evidence-only] [--repro-check]
#                      [--base REF@sha256:DIGEST --variant desktop|nvidia-open]   (the base must be pinned by digest)
#
# 1. syncs the build context (image/, src/tgos, data/, packaging/) from the repo to $LAB_ROOT/build/ctx
#    (Linux filesystem: podman build contexts on /mnt/c are slow); refuses CRLF line endings in scripts/units;
#    fetches what the compile step needs into it (packaging/look/build/fetch.sh; kept in $LAB_ROOT/build/fetched);
#    brings in the base (lab/bases.sh), which must have Universal Blue's signature: nothing is built without it
# 2. podman build --network=none (the build must not need the network) with a fixed SOURCE_DATE_EPOCH (base image
#    creation time, or the date floor of lab/bases.sh where that is later) and --rewrite-timestamp, so equal inputs should give an equal image digest (--repro-check
#    rebuilds with --no-cache under a second tag and compares the image ids)
# 3. records digest, size, labels, `bootc container lint`, the generated kargs.d file, os-release, the TGOS
#    payload and the file-level diff against the Bazzite base under evidence/M4/
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
source "$REPO/lab/bases.sh"
need podman skopeo tar sha256sum

TAG=localhost/tgos:dev
BUILD_ID="dev-$(date -u +%Y%m%d)"
NO_CACHE=()
EVIDENCE_ONLY=0
REPRO=0
EVID="$REPO/evidence/M4"
BASE_IMAGE="$DESKTOP_BASE"
VARIANT=desktop
while [[ $# -gt 0 ]]; do
  case "$1" in
    --tag) TAG="$2"; shift 2 ;;
    --base) BASE_IMAGE="$2"; shift 2 ;;
    --variant) VARIANT="$2"; shift 2 ;;
    --build-id) BUILD_ID="$2"; shift 2 ;;
    --no-cache) NO_CACHE=(--no-cache); shift ;;
    --evidence) EVID="$2"; shift 2 ;;
    --evidence-only) EVIDENCE_ONLY=1; shift ;;
    --repro-check) REPRO=1; shift ;;
    -h|--help) sed -n '2,16p' "$0"; exit 0 ;;
    *) die "unknown option $1" ;;
  esac
done

BUILD="$LAB_ROOT/build"; CTX="$BUILD/ctx"; LOGS="$BUILD/logs"
mkdir -p "$BUILD" "$LOGS" "$EVID"

# --- 1. context ---------------------------------------------------------------------------------------------------
log "syncing build context to $CTX"
rm -rf "$CTX"; mkdir -p "$CTX"
parts=(image src/tgos data)
[[ -d "$REPO/packaging" ]] && parts+=(packaging)
tar -C "$REPO" --exclude='__pycache__' --exclude='*.pyc' --owner=0 --group=0 -cf - "${parts[@]}" | tar -C "$CTX" -xf -
mkdir -p "$CTX/packaging"
# What the image build compiles needs packages and sources from the network, and the build has none: they come into the context here, checked by their sums, which so are part of
# the context's digest (D-501). A version without that folder needs nothing.
if [[ -e "$CTX/packaging/look/build/fetch.sh" ]]; then
  TGOS_BUILD_CACHE="${TGOS_BUILD_CACHE:-$BUILD/fetched}" bash "$CTX/packaging/look/build/fetch.sh" "$CTX/packaging/look/build/fetched" >&2 \
    || die "the packages for the compile step could not be fetched (see above): nothing is built"
fi
# The packages of the everyday programs: the only part of the context that comes from the network, each with the checksum of the repository's list (D-530).
if [[ -e "$REPO/packaging/apps/fetch.sh" ]]; then
  bash "$REPO/packaging/apps/fetch.sh" "$BUILD/rpms" || die "the packages of the everyday programs did not come (see above): nothing is built"
  rm -rf "$CTX/packaging/apps/rpms"; cp -r "$BUILD/rpms" "$CTX/packaging/apps/rpms"
fi
# The same rights everywhere: a Windows folder shows every file as rwxrwxrwx, a git checkout as 644 or 755. buildah records a digest of the context in the image's history, so the
# rights would change the digest of the result (found by comparing GitHub's build with the lab's), although build.sh installs every file with rights of its own.
find "$CTX" -type d -exec chmod 0755 {} +
find "$CTX" -type f -exec chmod 0644 {} +
grep -rlI --null '^#!' "$CTX" | xargs -0 -r chmod 0755
crlf=$(grep -rlI $'\r' "$CTX/image" "$CTX/packaging" "$CTX/src" "$CTX/data/protected-kargs.conf" 2>/dev/null || true)
[[ -z "$crlf" ]] || die "CRLF line endings in: $crlf"
( cd "$CTX" && find . -type f | LC_ALL=C sort | xargs sha256sum ) >"$BUILD/ctx.sha256"
CTX_DIGEST=$(sha256sum "$BUILD/ctx.sha256" | cut -d' ' -f1)

TGOS_VERSION=$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$CTX/src/tgos/__init__.py")
[[ -n "$TGOS_VERSION" ]] || die "cannot read tgos __version__"
checked_base "$BASE_IMAGE" || die "the base did not pass the check of its signature (see above): nothing is built"
# buildah writes the NAME under which it finds the base image into the result (history, annotation). If this machine also knows the base under a tag such as ":stable", the digest
# of the result would differ from that of any other machine, and GitHub could not arrive at the tested one. So the base must have no name here except its digest.
if [[ "$(podman image inspect "$BASE_IMAGE" --format '{{len .RepoTags}}')" != 0 ]]; then
  log "removing the tags of the base image in this storage: $(podman image inspect "$BASE_IMAGE" --format '{{.RepoTags}}')"
  podman untag "$BASE_IMAGE"; checked_base "$BASE_IMAGE" || die "the base did not pass the check of its signature (see above): nothing is built"
fi
[[ "$(podman image inspect "$BASE_IMAGE" --format '{{len .RepoTags}}')" == 0 ]] || die "the base image still has a tag in this storage"
BAZZITE_VERSION=$(podman image inspect "$BASE_IMAGE" --format '{{ index .Labels "org.opencontainers.image.version" }}')
IMAGE_VERSION="${BAZZITE_VERSION}-tgos.${TGOS_VERSION}"
CREATED=$(podman image inspect "$BASE_IMAGE" --format '{{ index .Labels "org.opencontainers.image.created" }}')
BASE_NAME=${BASE_IMAGE%@*}; BASE_DIGEST=${BASE_IMAGE#*@}
BASE_REVISION=$(podman image inspect "$BASE_IMAGE" --format '{{ index .Labels "org.opencontainers.image.revision" }}')
SDE=$(date -u -d "$CREATED" +%s)
# The image's date is its base's creation time, unless lab/bases.sh sets a later date floor for a take-back version (KI-09, D-088). Unset, nothing differs from a build before it.
FLOOR_NOTE=""
if [[ -n "${IMAGE_DATE_FLOOR:-}" ]]; then
  [[ "$IMAGE_DATE_FLOOR" =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$ ]] && FLOOR=$(date -u -d "$IMAGE_DATE_FLOOR" +%s 2>/dev/null) \
    || die "IMAGE_DATE_FLOOR in lab/bases.sh is not a date like 2026-12-07T04:43:55Z: '$IMAGE_DATE_FLOOR'; nothing is built"
  # A floor is the date of a version that was published, so it lies in the past. A later one is a typing error, and would make the build depend on when it runs.
  (( FLOOR <= $(date -u +%s) )) || die "IMAGE_DATE_FLOOR in lab/bases.sh, $IMAGE_DATE_FLOOR, is later than now; nothing is built"
  if (( FLOOR > SDE )); then
    SDE=$FLOOR; FLOOR_NOTE="the date floor of lab/bases.sh, $IMAGE_DATE_FLOOR, which is later than the base's date $CREATED"
  else
    FLOOR_NOTE="the base's date $CREATED; the date floor of lab/bases.sh, $IMAGE_DATE_FLOOR, is not later"
  fi
  log "image date: $FLOOR_NOTE"
fi

build() {  # build TAG LOGFILE [extra podman args]
  local tag="$1" logf="$2"; shift 2
  # The same times everywhere too. --rewrite-timestamp lowers only times later than SDE: a file older than the base would keep its time of this working tree, while a git
  # checkout is always newer and is lowered to SDE (review of 0.1.6, GH-1).
  find "$CTX" -exec touch -h -d "@$SDE" {} +
  podman build "$@" --pull=never --network=none -f "$CTX/image/Containerfile" \
    --source-date-epoch "$SDE" --rewrite-timestamp \
    --build-arg BASE_IMAGE="$BASE_IMAGE" --build-arg TGOS_VERSION="$TGOS_VERSION" \
    --build-arg TGOS_IMAGE_VERSION="$IMAGE_VERSION" --build-arg TGOS_BUILD_ID="$BUILD_ID" \
    --build-arg TGOS_CTX_DIGEST="$CTX_DIGEST" \
    --build-arg BASE_NAME="$BASE_NAME" --build-arg BASE_DIGEST="$BASE_DIGEST" --build-arg BASE_VERSION="$BAZZITE_VERSION" \
    --build-arg BASE_REVISION="$BASE_REVISION" --build-arg TGOS_VARIANT="$VARIANT" \
    -t "$tag" "$CTX" >"$logf" 2>&1
}

# The lines of the image's own checks (image/build/*-check.py and five more), wherever they stand in the build log. Its end alone lost those about the initramfs in 0.1.10.
CHECKS='^([a-z]+-check|root-programs|bootupd-record|own-name|quiet-start|TGOS initramfs)[:,] '
CHECKS_ARE="## every line of the image's checks"

# --- 2. build -----------------------------------------------------------------------------------------------------
if (( EVIDENCE_ONLY )); then
  LOG=$(ls -t "$LOGS"/image-build-*.log | head -1); secs="(not rebuilt: --evidence-only; see $LOG)"
  podman image exists "$TAG" || die "$TAG does not exist"
else
  LOG="$LOGS/image-build-$(date -u +%Y%m%dT%H%M%SZ).log"
  log "building $TAG ($IMAGE_VERSION, build id $BUILD_ID, SOURCE_DATE_EPOCH=$SDE); log: $LOG"
  start=$(date +%s)
  set +e; build "$TAG" "$LOG" "${NO_CACHE[@]}"; rc=$?; set -e
  secs=$(( $(date +%s) - start ))
  if [[ $rc -ne 0 ]]; then
    # Every line of the image's own checks, then the end of the log: a long list of findings would push the first ones out of the tail (the first build on GitHub, 2026-12-15).
    { if grep -qE "$CHECKS" "$LOG"; then
        echo "$CHECKS_ARE"; grep -E "$CHECKS" "$LOG"; echo "## the end of the build log"
      fi
      tail -60 "$LOG"; } | tee "$EVID/image-build-FAILED.txt"
    die "podman build failed (rc=$rc) after ${secs}s; see $LOG"
  fi
  rm -f "$EVID/image-build-FAILED.txt"
fi

# --- 3. evidence ---------------------------------------------------------------------------------------------------
set +o pipefail   # `cmd | head` below must not abort the script through SIGPIPE
ID=$(podman image inspect "$TAG" --format '{{.Id}}')
DIGEST=$(podman image inspect "$TAG" --format '{{.Digest}}')
SIZE=$(podman image inspect "$TAG" --format '{{.Size}}')
{
  echo "# TGOS image build ($(date -u +%Y-%m-%dT%H:%M:%SZ), lab/image-build.sh)"
  echo "tag:               $TAG"
  echo "image id:          $ID"
  echo "manifest digest:   $DIGEST"
  echo "size (bytes):      $SIZE"
  echo "build seconds:     $secs"
  echo "base image:        $BASE_IMAGE (Bazzite $BAZZITE_VERSION, created $CREATED)"
  echo "base signature:    Universal Blue's, checked in this run (lab/bases.sh)"
  echo "tgos version:      $TGOS_VERSION   image version: $IMAGE_VERSION   build id: $BUILD_ID"
  echo "SOURCE_DATE_EPOCH: $SDE (--rewrite-timestamp)"
  [[ -z "$FLOOR_NOTE" ]] || echo "image date:        $FLOOR_NOTE"
  echo "context digest:    $CTX_DIGEST (sha256 of the sorted per-file sha256 list, $BUILD/ctx.sha256)"
  echo "podman:            $(podman --version)"
  echo; echo "## layers (newest first)"
  podman history --format '{{.ID}} {{.Size}} {{.CreatedBy}}' "$TAG" | head -6 | cut -c1-160
  echo; echo "## labels"
  podman image inspect "$TAG" --format '{{range $k, $v := .Labels}}{{$k}}={{$v}}{{"\n"}}{{end}}' | sort
  echo; echo "$CHECKS_ARE"; grep -E "$CHECKS" "$LOG" | cut -c1-400
  echo; echo "## build log (tail, without the per-file install trace)"
  grep -vE '^\+ (install|ln) ' "$LOG" | tail -45 | cut -c1-400
} >"$EVID/image-build.txt"

# Evidence collected INSIDE the built image (no network; read-only inspection).
EVS="$BUILD/evidence-in-image.sh"
cat >"$EVS" <<'EOS'
#!/bin/bash
set -u
case "$1" in
lint)
  echo "## bootc container lint (fresh container of the built image)"; bootc container lint; echo "lint exit code: $?" ;;
kargs)
  echo "## /usr/lib/bootc/kargs.d"; ls -l /usr/lib/bootc/kargs.d
  for f in /usr/lib/bootc/kargs.d/*.toml; do echo "--- $f"; cat "$f"; done
  echo; echo "## TOML parse of the kargs.d file (what bootc will read)"
  python3 -I -c 'import tomllib,json; d=tomllib.load(open("/usr/lib/bootc/kargs.d/10-tgos-protected.toml","rb")); print(json.dumps(d))'
  echo; echo "## build report (gen-kargs)"; cat /usr/share/tgos/build/kargs-report.json
  echo; echo "## kernel"; ls /usr/lib/modules
  grep -E "^CONFIG_(LSM|BPF_LSM|SECURITY_LOCKDOWN_LSM|SECURITY_LOCKDOWN_LSM_EARLY|LOCK_DOWN_IN_EFI_SECURE_BOOT|MODULE_SIG_FORCE|INTEL_IOMMU_DEFAULT_ON)=" /usr/lib/modules/*/config
  echo; echo "## boot payload unchanged by the TGOS build (hash of /usr/lib/modules /usr/lib/efi /usr/lib/bootupd /usr/lib/ostree-boot /boot)"
  cat /usr/share/tgos/build/boot-path-digest.txt
  echo; echo "## compiled SELinux policy of the TGOS image (compare with the base below: TGOS adds no policy)"
  sha256sum /etc/selinux/targeted/policy/policy.*
  echo; echo "## rpm -V of the boot packages in the TGOS image: sha256 of the full output (compare with the base below)"
  rpm -V kernel-core shim-x64 grub2-efi-x64 2>&1 | sha256sum ;;
initramfs)
  # D-115: the initramfs is TGOS's own. The image's file and the build's record of it (build-initramfs.sh's
  # last line); release_judge.py judge_build accepts a changed initramfs only when the two name the same digest.
  for f in /usr/lib/modules/*/initramfs.img; do echo "image: $(sha256sum "$f")"; done
  echo "record: $(tail -n 1 /usr/share/tgos/build/initramfs-tgos.txt 2>/dev/null || echo none)" ;;
base-rpmv)
  echo "## compiled SELinux policy of the BASE image (TGOS must not change it)"; sha256sum /etc/selinux/targeted/policy/policy.*
  echo "## rpm -V of the boot packages in the BASE image: sha256 of the full output"
  echo "## (same sha256 as above => TGOS changed nothing rpm can see; 'T' = mtime only and 'missing .hmac' are the same in the base)"
  rpm -V kernel-core shim-x64 grub2-efi-x64 2>&1 | sha256sum
  rpm -V kernel-core shim-x64 grub2-efi-x64 2>&1 | head -12 ;;
contents)
  echo "## /usr/lib/os-release"; cat /usr/lib/os-release
  echo; echo "## /usr/share/tgos/image-info.json"; cat /usr/share/tgos/image-info.json
  echo; echo "## /usr/share/ublue-os/image-info.json (Bazzite's, unchanged: Bazzite's hardware/user setup reads it)"
  cat /usr/share/ublue-os/image-info.json; echo
  echo; echo "## runtime dependencies"; cat /usr/share/tgos/build/runtime-deps.txt
  echo; echo "## tgos"; tgos --version; ls -l /usr/bin/tgos /usr/libexec/tgos/
  echo; echo "## units"; ls -l /usr/lib/systemd/system/tgos-* /usr/lib/systemd/system/*.wants/tgos-* 2>&1
  for u in /usr/lib/systemd/system/tgos-*.service; do echo "$(systemctl is-enabled "${u##*/}" 2>&1)  ${u##*/}"; done
  echo; echo "## systemd-analyze verify (build time; empty = no diagnostics)"; cat /usr/share/tgos/build/systemd-analyze-verify.txt
  echo; echo "## shutdown ordering: tgos-bootentries-finalize stops AFTER the finalize units it is ordered Before="
  grep -E "^(DefaultDependencies|Before|After|Conflicts|RequiresMountsFor|WantsMountsFor|ExecStop)=" /usr/lib/systemd/system/tgos-bootentries-finalize.service
  echo "ostree-finalize-staged.service: $(grep -hE '^(ExecStop|Conflicts|Before)=' /usr/lib/systemd/system/ostree-finalize-staged.service | tr '\n' ' ')"
  echo "bootc-finalize-staged.service:  $(grep -hE '^(ExecStop|Conflicts|Before)=' /usr/lib/systemd/system/bootc-finalize-staged.service | tr '\n' ' ')"
  echo; echo "## GRUB: bootupd static config sources custom.cfg after blscfg (where the General entries live)"
  ls /usr/lib/bootupd/grub2-static/configs.d/; cat /usr/lib/bootupd/grub2-static/configs.d/41_custom.cfg
  echo; echo "## polkit"; ls -l /usr/share/polkit-1/actions/org.tgos.*
  grep -E "action id|allow_active|exec.path" /usr/share/polkit-1/actions/org.tgos.mode.policy
  echo; echo "## SELinux policy store: TGOS adds no module (sha256 of the compiled policy; compare with the base below)"
  sha256sum /etc/selinux/targeted/policy/policy.*; semodule -l | grep -ciE "tgos" | sed 's/^/modules named tgos: /'
  echo; echo "## protected-mode hardening (CAP_SYS_RAWIO bounding-set drop) and its self-test unit"
  grep -E "^(ConditionKernelCommandLine|DefaultDependencies|Before|ExecStart)=" /usr/lib/systemd/system/tgos-protected-hardening.service /usr/lib/systemd/system/tgos-protected-selftest.service
  echo; echo "## packaging hooks installed (packaging/*/install.sh)"
  ls -l /usr/share/applications/org.tgos.* /usr/bin/tgos-dashboard /usr/libexec/tgos/tgos-dashboard-helper /usr/lib/systemd/system/tgos-status.service 2>&1
  echo; echo "## well-known keys shipped (SPKI sha256)"
  python3 -I -c 'import sys; sys.path.insert(0, "/usr/lib/tgos/src"); from tgos.policy.wellknown import WellKnownKeys; [print(k.id, k.spki_sha256, "epic_listed" if k.epic_listed else "not-counted") for k in WellKnownKeys.load().keys]'
  echo; echo "## tgos bootentries/mode: CLI wiring (help only; /boot is not populated inside a container image)"
  tgos bootentries --help | head -3; tgos mode --help | head -3 ;;
esac
EOS

podman run --rm --network=none -v "$EVS:/ev.sh:ro" --entrypoint /bin/bash "$TAG" /ev.sh lint >"$EVID/bootc-lint.txt" 2>&1 || true
{ podman run --rm --network=none -v "$EVS:/ev.sh:ro" --entrypoint /bin/bash "$TAG" /ev.sh kargs || true
  echo; podman run --rm --network=none -v "$EVS:/ev.sh:ro" --entrypoint /bin/bash "$BASE_IMAGE" /ev.sh base-rpmv || true
} >"$EVID/kargs-and-kernel.txt" 2>&1
podman run --rm --network=none -v "$EVS:/ev.sh:ro" --entrypoint /bin/bash "$TAG" /ev.sh contents >"$EVID/image-contents.txt" 2>&1 || true
podman run --rm --network=none -v "$EVS:/ev.sh:ro" --entrypoint /bin/bash "$TAG" /ev.sh initramfs >"$EVID/initramfs.txt" 2>&1 || true
# D-230: bootupd's records in the finished image, against the shim and GRUB in it. release_judge.py judge_build asks for this line.
podman run --rm --network=none -v "$REPO/image/build/bootupd-record.py:/bootupd-record.py:ro" --entrypoint /usr/bin/python3 "$TAG" -I -B /bootupd-record.py --check >"$EVID/bootupd-record.txt" 2>&1 || true
# D-231: once more in the finished image, with the folders that are hidden during the build: no program may have more rights than the list says.
podman run --rm --network=none -v "$REPO/image/build/root-programs.py:/root-programs.py:ro" --entrypoint /usr/bin/python3 "$TAG" -I -B /root-programs.py --check >"$EVID/root-programs.txt" 2>&1 || true

# File-level difference between the Bazzite base and TGOS (A = added, C = changed, D = deleted). A list that podman could not make is no "nothing changed".
changes=$(podman image diff "$BASE_IMAGE" "$TAG") || die "podman could not compare $TAG with $BASE_IMAGE"
{
  echo "# podman image diff $BASE_IMAGE $TAG ($(date -u +%Y-%m-%dT%H:%M:%SZ))"
  echo "# Directories whose metadata changed are listed as C. Under /usr/lib/modules, /usr/lib/efi, /usr/lib/bootupd and /boot only"
  echo "# TGOS's initramfs (D-115) and bootupd's records EFI.json and BIOS.json (D-230) may appear (kernel, shim, GRUB untouched)."
  LC_ALL=C sort -k2 <<<"$changes"
} >"$EVID/image-diff-vs-bazzite.txt" 2>&1
bad=$(grep -E '^([ACD] /(usr/lib/(modules|efi|bootupd|ostree-boot)|boot)/|[AD] /usr/lib/modules$|[ACD] /(usr/lib/(efi|bootupd|ostree-boot)|boot)$)' "$EVID/image-diff-vs-bazzite.txt" || true)
[[ -z "$bad" ]] || log "WARNING: boot payload paths differ from the base: $bad"

# Boot-path reference values (round 3, K-1/MB-2): the verifier accepts only shim and GRUB builds whose Authenticode
# digests are in data/reference/{shim,grub}-allowlist.json. An image whose payload is not listed would fail K-1 on
# every installation, so the build fails here instead (add new builds with tools/refvalues.py add-package/add-grub).
REF=$(mktemp -d "$BUILD/refcheck.XXXXXX")
cid=$(podman create --pull=never "$TAG" /bin/true)
podman cp "$cid:/usr/lib/efi" "$REF/efi" >/dev/null; podman rm "$cid" >/dev/null
{
  echo "# boot-path reference check ($(date -u +%Y-%m-%dT%H:%M:%SZ)): Authenticode of the image's EFI payload vs data/reference"
  missing=0
  while IFS= read -r f; do
    a=$(python3 -I "$REPO/tools/refvalues.py" authenticode "$f" | cut -d' ' -f1)
    case "${f##*/}" in
      shimx64.efi) list=shim-allowlist.json ;;
      grubx64.efi) list=grub-allowlist.json ;;
      *) continue ;;
    esac
    if grep -q "\"$a\"" "$REPO/data/reference/$list"; then echo "OK      $a  ${f#"$REF"/}  ($list)"
    else echo "MISSING $a  ${f#"$REF"/}  (not in $list)"; missing=$((missing + 1)); fi
  done < <(find "$REF/efi" -type f \( -name shimx64.efi -o -name grubx64.efi \) | LC_ALL=C sort)
  echo "missing: $missing"
} | tee "$EVID/boot-path-refcheck.txt"
[[ "$REF" == "$BUILD"/refcheck.* ]] && rm -rf -- "$REF"
grep -q '^missing: 0$' "$EVID/boot-path-refcheck.txt" \
  || die "the image's shim/GRUB build is not in data/reference (K-1 would fail on every installation); see $EVID/boot-path-refcheck.txt"

# A frame that this image's KWin cannot use would end every session with its first window, so windows are opened once before anybody gets the image (packaging/look/try-windows.py)
if [[ -f "$REPO/packaging/look/try-windows.py" ]]; then
  tried=0
  podman run --rm --network=none --privileged --pull=never -v "$REPO/packaging/look/try-windows.py:/try.py:ro" "$TAG" python3 -I /try.py >"$EVID/windows.txt" 2>&1 || tried=$?
  cat "$EVID/windows.txt"
  case $tried in 0) ;; 3) log "WARNING: nobody has opened a window in this image" ;; *) die "windows do not work in $TAG; see $EVID/windows.txt" ;; esac
fi

if (( REPRO )); then
  log "reproducibility check: rebuilding with --no-cache as $TAG-repro, from a context with other file times (a month older than the base, like an old working tree)"
  find "$CTX" -exec touch -h -d "@$((SDE - 30 * 86400))" {} +
  RLOG="$LOGS/image-build-repro-$(date -u +%Y%m%dT%H%M%SZ).log"
  build "$TAG-repro" "$RLOG" --no-cache || die "repro build failed; see $RLOG"
  RID=$(podman image inspect "$TAG-repro" --format '{{.Id}}')
  {
    echo "# reproducibility check ($(date -u +%Y-%m-%dT%H:%M:%SZ)): same context with other file times, --no-cache rebuild"
    echo "first build:  id $ID"
    echo "second build: id $RID"
    if [[ "$ID" == "$RID" ]]; then echo "RESULT: identical image id (config + layer digests)"; else
      echo "RESULT: image ids DIFFER; differing layer content follows"
      podman image inspect "$TAG" --format '{{range .RootFS.Layers}}{{println .}}{{end}}' | tail -3 >"$BUILD/l1"
      podman image inspect "$TAG-repro" --format '{{range .RootFS.Layers}}{{println .}}{{end}}' | tail -3 >"$BUILD/l2"
      diff "$BUILD/l1" "$BUILD/l2" || true
      podman image diff "$TAG" "$TAG-repro" | head -40
    fi
  } >"$EVID/reproducibility.txt" 2>&1
  podman rmi "$TAG-repro" >/dev/null 2>&1 || true
fi

log "built $TAG id=$ID digest=$DIGEST in ${secs}s; evidence in $EVID"
echo "$TAG $ID $DIGEST"
