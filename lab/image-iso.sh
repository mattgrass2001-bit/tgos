#!/usr/bin/env bash
# TGOS installation media + lab disk image via bootc-image-builder (milestone M4). Builds only, never boots.
#
#   lab/image-iso.sh [--qcow2] [--iso] [--iso-unattended] [--all] [--image REF] [--out DIR] [--replace]
#   lab/image-iso.sh --iso-unattended --stock --image REF    (REF: a stock Bazzite, checked into podman's storage first)
#
#   --qcow2           LAB disk image for fast lab VMs: user tgos (wheel, passwordless sudo), lab SSH key,
#                     console password                                  -> $OUT/tgos-<version>-x86_64-LAB.qcow2
#   --iso             interactive Anaconda installer (the deliverable)  -> $OUT/tgos-<version>-x86_64-installer.iso
#                     (bootc-image-builder's ISO, then lab/iso-interactive-finish.sh)
#   --iso-unattended  LAB ONLY: wipes vda, user tgos + lab SSH key, powers off
#                                                                       -> $OUT/tgos-<version>-x86_64-LAB-unattended.iso
#   --stock           with --iso-unattended only: a stock Bazzite as Bazzite's own installer leaves it, for the test of
#                     tools/switch-from-bazzite.py (lab/bazzite-switch-test.sh). Only the lab's login and the MOK step of
#                     interactive.ks (Bazzite's installer queues the same key with the same password), none of TGOS's
#                     fragments          -> $LAB_IMAGES/stock-bazzite/stock-bazzite-<version>-x86_64-LAB-unattended.iso
#   --out DIR         write the outputs into DIR instead of $LAB_IMAGES/tgos (for example a developer build that still carries
#                     a released version's number)
#   --replace         allow writing over the outputs of a RELEASED version (see guard_outputs below); without it the script
#                     stops before it builds anything
#
# bootc-image-builder (pinned by digest) runs from rootful podman with the host's container storage mounted, so it
# reads localhost/tgos:dev exactly as built by lab/image-build.sh (no registry involved).
#
# Installer runtime repositories: bootc-image-builder builds the Anaconda environment of an ISO from the RPM
# repositories of the distribution named by the payload's os-release (ID-VERSION_ID). TGOS is ID=tgos, for which
# it has no built-in definition ("requested repository not found: for distribution tgos-45"; it does not fall
# back to ID_LIKE, and this version reads no repository files from disk - evidence/M4/bib-repository-lookup.txt).
# The ISO builds therefore pass Fedora 45's own repositories with --force-repo. Packages from --force-repo are
# not GPG-checked by osbuild, so after each ISO build EVERY RPM in the osbuild source cache is verified with
# rpmkeys against the Fedora 45 key alone (evidence/M4/installer-rpm-signatures.txt); the script fails otherwise.
# Installer runtime packages (KI-06, KI-118, D-114): the pinned bootc-image-builder (image-builder 89.0.0) takes them from its
# built-in Fedora image type "bootc-rpm-installer", which lacks Fedora's graphics firmware and MediaTek's Wi-Fi firmware. The ISO
# builds therefore read image-builder's definitions from image/installer/bib-defs (its own v89.0.0 files, byte for byte, plus
# amd-, intel- and nvidia-gpu-firmware and mt7xxx-firmware; see the README there) through image-builder's switch
# IMAGE_BUILDER_EXPERIMENTAL=yamldir. A build stops unless its log says that the folder was read, and unless
# tools/installer-firmware-check.py finds the firmware in the ISO's initrd and install.img
# (evidence: installer-firmware-<build>.txt, and bib-defs-<build>.sha256 for the definitions that were used).
# Every output gets a SHA-256 sum; sizes and sums are appended to evidence/M4/artifacts.txt.
# The lab console password (qcow2 + unattended ISO) is generated once into $OUT/lab-console-password (0600); only
# its SHA-512 crypt hash goes into the build configurations, and evidence copies are redacted.
# BIB_CPUS (default 0-9) limits the CPUs of the build: the compressor starts one thread per CPU, each needs memory, and the
# whole lab has 8 GB.
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
need podman sha256sum rpmkeys openssl xorriso implantisomd5 mcopy

BIB=quay.io/centos-bootc/bootc-image-builder@sha256:851523884a476a8131415c07084bd73d8d7d9ed084e3d3faf210feda59b64332
IMAGE=localhost/tgos:dev
BIB_DEFS="$REPO/image/installer/bib-defs"   # image-builder's definitions for the ISO builds (KI-06; README there)
OUT="$LAB_IMAGES/tgos"
EVID="${EVID:-$REPO/evidence/M4}"          # e.g. EVID=$REPO/evidence/M4/0.1.2/iso
BUILD="$LAB_ROOT/build"
FEDORA_REPOS=(https://dl.fedoraproject.org/pub/fedora/linux/releases/45/Everything/x86_64/os/
              https://dl.fedoraproject.org/pub/fedora/linux/updates/45/Everything/x86_64/)
FEDORA_KEY=/usr/share/pki/rpm-gpg/RPM-GPG-KEY-fedora-45-primary
FEDORA_KEY_FPR=4f50a6114cd5c6976a7f1179655a4b02f577861e
DO_QCOW=0; DO_ISO=0; DO_ISO_U=0; STOCK=0; REPLACE=0; OUT_ARG=
while [[ $# -gt 0 ]]; do
  case "$1" in
    --qcow2) DO_QCOW=1; shift ;;
    --iso) DO_ISO=1; shift ;;
    --iso-unattended) DO_ISO_U=1; shift ;;
    --all) DO_QCOW=1; DO_ISO=1; DO_ISO_U=1; shift ;;
    --image) IMAGE="$2"; shift 2 ;;
    --stock) STOCK=1; shift ;;
    --out) OUT_ARG="${2:?--out DIR}"; shift 2 ;;
    --replace) REPLACE=1; shift ;;
    -h|--help) sed -n '2,/^[^#]/{/^#/p}' "$0"; exit 0 ;;
    *) die "unknown option $1" ;;
  esac
done
(( DO_QCOW + DO_ISO + DO_ISO_U )) || die "nothing to build (use --qcow2, --iso, --iso-unattended or --all)"
(( ! STOCK || (DO_ISO_U && ! DO_ISO && ! DO_QCOW) )) || die "--stock builds only --iso-unattended"
[[ $STOCK == 0 || "$IMAGE" == ghcr.io/ublue-os/bazzite* ]] || die "--stock needs --image with a stock Bazzite (ghcr.io/ublue-os/bazzite...)"
(( ! STOCK )) || OUT="$LAB_IMAGES/stock-bazzite"   # not next to TGOS's ISOs: lab/image-install-test.sh takes the newest of those by default
[[ -z "$OUT_ARG" ]] || OUT="$OUT_ARG"
(( ! (DO_ISO || DO_ISO_U) )) || need python3 unsquashfs   # tools/installer-firmware-check.py
mkdir -p "$OUT" "$EVID" "$BUILD/bib-store" "$BUILD/bib-rpmmd" "$BUILD/bib-config" "$BUILD/logs"
podman image exists "$BIB" || podman pull "$BIB"
podman image exists "$IMAGE" || die "$IMAGE not in root container storage (run lab/image-build.sh)"
IMAGE_ID=$(podman image inspect "$IMAGE" --format '{{.Id}}')
VERSION=$(podman image inspect "$IMAGE" --format '{{ index .Labels "org.opencontainers.image.version" }}')
[[ -n "$VERSION" ]] || die "$IMAGE has no org.opencontainers.image.version label"
# The installer shows the desktop's letters, and those of ten languages that it offers as empty boxes without them. Here, because a font that a new base has moved would stop the build only after the ISO is made
FONTS=()
if (( DO_ISO )) && [[ -d "$REPO/packaging/look" ]]; then
  rm -rf "$BUILD/installer-fonts"; mkdir -p "$BUILD/installer-fonts"
  podman run --rm --pull=never --network=none "$IMAGE" bash -c 'cd /usr/share/fonts && tar -cf - adwaita-sans-fonts/AdwaitaSans-Regular.ttf \
    google-noto-vf/NotoSans{Bengali,Gujarati,Gurmukhi,Kannada,Oriya,Sinhala,Tamil,Telugu,Thai}\[wght\].ttf' | tar -xf - -C "$BUILD/installer-fonts" --strip-components=1 || die "$IMAGE lacks a font for the installer's look (tar names it above)"
  FONTS=("$BUILD"/installer-fonts/*.ttf)
fi
# The installer stops when the EFI partition has less room than NEEDS_MB of shared-efi.ks: this image's boot files have to fit into it twice (D-179).
if (( ! STOCK && DO_ISO + DO_ISO_U )); then
  boot_mb=$(podman run --rm --pull=never --network=none "$IMAGE" du -sl --apparent-size -B1M /usr/lib/efi | cut -f1)   # FAT has no hard links
  needs_mb=$(sed -n 's/^NEEDS_MB=//p' "$REPO/image/installer/shared-efi.ks")
  (( boot_mb > 0 && 2 * boot_mb + 2 <= needs_mb )) || die "the image's boot files take $boot_mb MB, and image/installer/shared-efi.ks asks for $needs_mb MB on the EFI partition"
fi

# A released version's outputs are never written over by accident. On 2026-12-15 (E-206) a developer build that still called
# itself 0.1.8 wrote under 0.1.8's names: it replaced the 0.1.8 LAB ISO's .osbuild-manifest.json, and SHA256SUMS then listed
# the new file. A version counts as released when release/ holds its installer ISO's checksum (added after the tag). For a
# version that is not released yet, a build writes over its own earlier outputs as before (a release run's continuation).
guard_outputs() {  # guard_outputs FINAL_NAME...: stops before any build if this run would write over a released version's files
  local released="$REPO/release/tgos-$VERSION-x86_64-installer.iso.sha256" n f hit=()
  if [[ ! -f "$released" ]]; then log "not a released version in this checkout (no $released): outputs of $VERSION may be replaced"; return 0; fi
  # the release run's own evidence folder of that version (evidence/M4/<x.y.z>/iso) is part of its record too
  [[ "$(realpath -m "$EVID")" != "$(realpath -m "$REPO/evidence/M4/${VERSION##*tgos.}/iso")" ]] || hit+=("$EVID (the release run's evidence of $VERSION)")
  for n in "$@"; do
    for f in "$OUT/$n" "$OUT/$n.sha256" "$OUT/$n.osbuild-manifest.json" "$OUT/$n.bib" "$OUT/$n.FAILED-firmware-check"; do
      [[ ! -e "$f" && ! -L "$f" ]] || hit+=("$f")
    done
  done
  (( ${#hit[@]} )) || return 0
  if (( REPLACE )); then log "--replace: writing over ${#hit[@]} file(s) of the released version $VERSION in $OUT"; return 0; fi
  printf '  %s\n' "${hit[@]}" >&2
  die "$VERSION is a released version ($released) and this build would write over the ${#hit[@]} file(s) above. Build into another folder with --out DIR, or pass --replace if that is really meant"
}
FINALS=()
(( ! DO_QCOW )) || FINALS+=("tgos-$VERSION-x86_64-LAB.qcow2")
(( ! DO_ISO )) || FINALS+=("tgos-$VERSION-x86_64-installer.iso")
if (( DO_ISO_U )); then if (( STOCK )); then FINALS+=("stock-bazzite-$VERSION-x86_64-LAB-unattended.iso"); else FINALS+=("tgos-$VERSION-x86_64-LAB-unattended.iso"); fi; fi
guard_outputs "${FINALS[@]}"

# --- bootc-image-builder configs, assembled from the kickstart fragments in image/installer/ ----------------------
#   interactive (deliverable): clock.ks + shared-efi.ks + protected-kargs.ks + update-source.ks + interactive.ks
#   unattended (lab only):     unattended-lab.ks.in (lab SSH key + console password hash filled in) + the same five, so that the
#                              lab's install test goes through the clock, the MOK queue and the key file of the deliverable too
KS="$REPO/image/installer"
INTERACTIVE_CFG="$BUILD/bib-config/config-interactive.toml"
UNATTENDED_CFG="$BUILD/bib-config/config-unattended.toml"     # contains the lab public key + a password hash
QCOW2_CFG="$BUILD/bib-config/config-qcow2-lab.toml"           # idem
write_cfg() {  # write_cfg OUT HEADER KICKSTART-TEXT: TOML literal multi-line string, kickstart kept verbatim
  [[ "$3" != *"'''"* ]] || die "kickstart text must not contain ''' (TOML literal string delimiter)"
  ( umask 077
    printf '# GENERATED by lab/image-iso.sh from image/installer/ - %s\n[customizations.installer.kickstart]\ncontents = '"'''"'\n%s\n'"'''"'\n' \
      "$2" "$3" >"$1" )
}
enable_locale_screens() {  # enable_locale_screens CONFIG
  # bootc-image-builder leaves these two Anaconda modules out by default, and without them the installer has no screens (and ignores the
  # kickstart commands) for language, keyboard layout and time zone: everybody would get an English system with a US keyboard (found by
  # hand, DEVELOPMENT.md E-051).
  cat >>"$1" <<'EOF'

[customizations.installer.modules]
enable = ["org.fedoraproject.Anaconda.Modules.Localization", "org.fedoraproject.Anaconda.Modules.Timezone"]
EOF
}
lab_password_hash() {  # SHA-512 crypt hash of the lab console password (clear text only in $OUT, mode 0600)
  local pwfile="$OUT/lab-console-password"
  if [[ ! -s "$pwfile" ]]; then
    ( umask 077; head -c 18 /dev/urandom | base64 | tr -dc 'A-Za-z0-9' | head -c 20 >"$pwfile" )
  fi
  chmod 600 "$pwfile"
  openssl passwd -6 -stdin <"$pwfile"
}
make_interactive_cfg() {
  write_cfg "$INTERACTIVE_CFG" "interactive installer (deliverable)" "$(cat "$KS/clock.ks" "$KS/shared-efi.ks" "$KS/protected-kargs.ks" "$KS/update-source.ks" "$KS/interactive.ks")"
  enable_locale_screens "$INTERACTIVE_CFG"
  cp "$INTERACTIVE_CFG" "$EVID/bib-config-interactive.toml"
}
make_unattended_cfg() {
  ensure_lab_key
  local hash ks
  hash=$(lab_password_hash)
  ks=$(sed -e "s|@LAB_SSH_PUBKEY@|$(cat "$LAB_KEYS/lab_ed25519.pub")|g" -e "s|@CONSOLE_PASSWORD_HASH@|${hash//|/\\|}|g" \
        "$KS/unattended-lab.ks.in")
  [[ "$ks" != *"@LAB_SSH_PUBKEY@"* && "$ks" != *"@CONSOLE_PASSWORD_HASH@"* ]] || die "kickstart templating failed"
  # Same MOK step as the interactive ISO (interactive.ks: queue the Universal Blue key, confirmed in MokManager at
  # the first boot), so the lab install test exercises the real enrollment flow.
  if (( ${STOCK:-0} )); then   # only the MOK step: the first %post of interactive.ks, as Bazzite's own installer does it
    local mok; mok=$(sed -n '/^%post --erroronfail --log=\/root\/tgos-ks-mok.log$/,/^%end$/p' "$KS/interactive.ks")
    [[ "$mok" == *"mokutil --import"* && "$mok" == *"%end" ]] || die "the MOK step of interactive.ks was not found"
    write_cfg "$UNATTENDED_CFG" "LAB ONLY unattended installer of a STOCK Bazzite (wipes vda)" "$ks
$mok"
  else
  write_cfg "$UNATTENDED_CFG" "LAB ONLY unattended installer (wipes vda)" "$ks
$(cat "$KS/clock.ks" "$KS/shared-efi.ks" "$KS/protected-kargs.ks" "$KS/update-source.ks" "$KS/interactive.ks")"
  fi
  enable_locale_screens "$UNATTENDED_CFG"
  sed -E 's/(--password=)[^ ]+/\1<redacted>/; s/\$6\$[^ ]+/<redacted hash>/g' "$UNATTENDED_CFG" >"$EVID/bib-config-unattended-LAB.toml"
}
make_qcow2_cfg() {  # LAB disk image: login for the lab tooling (vm-ssh.sh user tgos), nothing else changes
  ensure_lab_key
  local hash; hash=$(lab_password_hash)
  ( umask 077
    cat >"$QCOW2_CFG" <<EOF
# GENERATED by lab/image-iso.sh - LAB ONLY disk image (user tgos: wheel, passwordless sudo, lab SSH key)
[[customizations.user]]
name = "tgos"
password = "$hash"
key = "$(cat "$LAB_KEYS/lab_ed25519.pub")"
groups = ["wheel"]

[[customizations.files]]
path = "/etc/sudoers.d/90-tgos-lab"
mode = "0440"
data = "tgos ALL=(ALL) NOPASSWD: ALL\n"

[[customizations.files]]
path = "/etc/ssh/sshd_config.d/40-tgos-lab.conf"
mode = "0644"
data = "PasswordAuthentication no\n"

[[customizations.filesystem]]
mountpoint = "/"
minsize = "40 GiB"
EOF
  )
  sed -E 's/^(password = ).*/\1"<redacted>"/' "$QCOW2_CFG" >"$EVID/bib-config-qcow2-LAB.toml"
}

bib() {  # bib TYPE OUTDIR CONFIG [extra args]
  local type="$1" outdir="$2" cfg="$3"; shift 3
  local cfgargs=() defs=() level=()
  [[ -n "$cfg" ]] && cfgargs=(-v "$cfg:/config.toml:ro")
  if [[ "$type" == anaconda-iso ]]; then
    # The installer's packages from image/installer/bib-defs (KI-06). --log-level makes image-builder print that it read them
    # (without it, image-builder throws its warnings away); build_one stops when the line is missing.
    defs=(-v "$BIB_DEFS:/tgos-bib-defs:ro" -e IMAGE_BUILDER_EXPERIMENTAL=yamldir=/tgos-bib-defs)
    level=(--log-level info)
  fi
  podman run --rm --privileged --pull=never --cpuset-cpus "${BIB_CPUS:-0-9}" \
    --security-opt label=type:unconfined_t \
    -v /var/lib/containers/storage:/var/lib/containers/storage \
    -v "$outdir:/output" -v "$BUILD/bib-store:/store" -v "$BUILD/bib-rpmmd:/rpmmd" "${cfgargs[@]}" "${defs[@]}" \
    "$BIB" "${level[@]}" build --type "$type" --rootfs btrfs --progress verbose "$@" "$IMAGE"
}

BIB_DEFS_READ='WARNING: using experimental override dir "/tgos-bib-defs"'   # image-builder 89.0.0's words (pkg/distro/defs/loader.go)
bib_defs_sums() {  # the definitions an ISO build used: SHA-256 of each file, then of that list (for the release's record)
  local list
  list=$(cd "$BIB_DEFS" && find . -type f -name '*.yaml' | LC_ALL=C sort | xargs -d '\n' sha256sum) || return 1
  [[ -n "$list" ]] || return 1
  printf '# image/installer/bib-defs, read by image-builder through IMAGE_BUILDER_EXPERIMENTAL=yamldir (KI-06)\n%s\ntotal %s\n' \
    "$list" "$(sha256sum <<<"$list" | cut -d' ' -f1)"
}
check_installer_firmware() {  # check_installer_firmware NAME ISO LOG: stop unless bib-defs was read and the ISO has the firmware
  local name="$1" iso="$2" logf="$3"
  if ! grep -qF "$BIB_DEFS_READ" "$logf"; then   # the ISO is moved aside in both cases, so that no later step takes it for a good one
    mv -f "$iso" "$iso.FAILED-firmware-check"
    die "bootc-image-builder did not say that it read $BIB_DEFS (no '$BIB_DEFS_READ' in $logf): the installer would lack the graphics and Wi-Fi firmware (KI-06, KI-118); the ISO is now $iso.FAILED-firmware-check"
  fi
  bib_defs_sums >"$EVID/bib-defs-$name.sha256" || die "cannot list $BIB_DEFS"
  if ! python3 -I "$REPO/tools/installer-firmware-check.py" "$iso" >"$EVID/installer-firmware-$name.txt" 2>&1; then
    tail -20 "$EVID/installer-firmware-$name.txt" >&2
    mv -f "$iso" "$iso.FAILED-firmware-check"
    die "$(basename "$iso") lacks the graphics or Wi-Fi firmware, or could not be checked (KI-06, KI-118): $EVID/installer-firmware-$name.txt; the ISO is now $iso.FAILED-firmware-check"
  fi
  tail -1 "$EVID/installer-firmware-$name.txt"
}

record() {  # record NAME FILE
  local name="$1" f="$2" sum size
  sum=$(sha256sum "$f" | cut -d' ' -f1)
  size=$(stat -c %s "$f")
  echo "$sum  $(basename "$f")" >"$f.sha256"
  printf '%-16s %s\n  sha256 %s\n  size   %s bytes (%s)\n  image  %s (id %s)\n  built  %s with %s\n' "$name" "$f" "$sum" \
    "$size" "$(numfmt --to=iec "$size")" "$IMAGE" "$IMAGE_ID" "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$BIB" | tee -a "$EVID/artifacts.txt"
}

verify_installer_rpms() {  # every RPM osbuild downloaded must carry a valid signature by the Fedora 45 key
  local root="$BUILD/rpmkeys-fedora45" src="$BUILD/bib-store/sources/org.osbuild.files" f out n=0 bad=0 other=0
  rm -rf "$root"; mkdir -p "$root"
  rpmkeys --root "$root" --import "$FEDORA_KEY" || die "cannot import $FEDORA_KEY"
  {
    echo "# $(date -u +%Y-%m-%dT%H:%M:%SZ): RPM signature check of the osbuild source cache ($src)"
    echo "# keystore: an empty rpm root holding ONLY $FEDORA_KEY"
    gpg --show-keys --with-fingerprint "$FEDORA_KEY" 2>/dev/null | sed 's/^/#   /' || true
    for f in "$src"/*; do
      [[ -f "$f" ]] || continue
      # The cache also holds inline files from the build configurations (customizations.files, kickstart pieces):
      # anything without the RPM lead magic (ed ab ee db) is listed, not signature-checked.
      if [[ "$(head -c 4 "$f" | od -An -tx1 | tr -d ' \n')" != edabeedb ]]; then
        other=$((other + 1)); echo "NOT-RPM ${f##*/}: $(stat -c %s "$f") bytes, $(file -b "$f" | cut -c1-60)"; continue
      fi
      n=$((n + 1))
      # Judge only rpmkeys' verdict lines: the file name is a hex digest, which can contain "bad" by chance.
      out=$(rpmkeys --root "$root" --checksig -v "$f" 2>&1 | sed "s|^$f:||") || true
      if grep -q "key fingerprint: $FEDORA_KEY_FPR: OK" <<<"$out" && ! grep -qE "NOT OK|BAD|NOKEY" <<<"$out"; then :; else
        bad=$((bad + 1)); echo "FAIL ${f##*/}: $(rpm -qp --qf '%{NVRA}' "$f" 2>/dev/null) $(tr '\n' ' ' <<<"$out" | cut -c1-300)"
      fi
    done
    echo "non-RPM inline files in the cache (not packages): $other"
    echo "checked $n RPMs: $((n - bad)) signed by Fedora 45 ($FEDORA_KEY_FPR) with valid header+payload digests, $bad failed"
    echo "kernel/shim/grub of the installer runtime:"
    for f in "$src"/*; do rpm -qp --qf '%{NAME} %{NVRA} %{RSAHEADER:pgpsig}\n' "$f" 2>/dev/null; done \
      | grep -E "^(kernel-core|shim-x64|grub2-efi-x64-cdboot|grub2-efi-x64|anaconda-core|lorax|bootc|skopeo) " | sort | sed 's/^/  /' || true
  } >"$EVID/installer-rpm-signatures.txt" 2>&1
  tail -12 "$EVID/installer-rpm-signatures.txt"
  (( bad == 0 && n > 0 )) || die "installer RPM signature verification failed ($bad of $n); see $EVID/installer-rpm-signatures.txt"
}

manifest_summary() {  # condensed view of the osbuild manifest bootc-image-builder generated (kept next to the artifact)
  python3 -I - "$1" <<'PY'
import base64, json, re, sys
m = json.load(open(sys.argv[1]))
print(f"# osbuild manifest {sys.argv[1]} (version {m.get('version')})")
for p in m["pipelines"]:
    print(f"pipeline {p['name']}: " + " ".join(s["type"].removeprefix("org.osbuild.") for s in p.get("stages", [])))
interesting = ("org.osbuild.kickstart", "org.osbuild.anaconda", "org.osbuild.bootc.install-to-filesystem",
               "org.osbuild.grub2.iso", "org.osbuild.xorrisofs", "org.osbuild.skopeo", "org.osbuild.mkfs.btrfs",
               "org.osbuild.btrfs.subvol", "org.osbuild.dracut", "org.osbuild.qemu")
for p in m["pipelines"]:
    for s in p.get("stages", []):
        if s["type"] in interesting:
            print(f"[{p['name']}] {s['type']}: {json.dumps(s.get('options', {}))[:700]}")
for kind, src in m.get("sources", {}).items():
    items = src.get("items", {})
    print(f"source {kind}: {len(items)} items")
    if kind == "org.osbuild.inline":
        for v in items.values():
            txt = base64.b64decode(v["data"]).decode() if v.get("encoding") == "base64" else v.get("data", "")
            redacted = "\n".join(l if "--password=" not in l else l.split("--password=")[0] + "--password=<redacted>"
                                 for l in re.sub(r"[$]6[$][^ ]+", "<redacted hash>", txt).splitlines())
            print("--- inline file (kickstart written to the ISO as /osbuild.ks):\n" + redacted)
PY
}

REFUSED='error[^a-z].*downloading|errors? (during )?downloading|(failed to|cannot|could not) download|status code: [45]|could ?n.t resolve|could not resolve|connection (reset|refused|timed out)|timeout was reached|no more mirrors|mirrors were tried|returned error: [45]|http[/ 0-9.]*(error )?[45][0-9][0-9]'
build_one() {  # build_one NAME TYPE CONFIG RESULT_RELPATH FINAL_NAME [extra bib args]
  local name="$1" type="$2" cfg="$3" rel="$4" final="$5" dir="$BUILD/bib-out/$1" logf start rc
  shift 5
  logf="$BUILD/logs/bib-$name-$(date -u +%Y%m%dT%H%M%SZ).log"
  log "building $name ($type) from $IMAGE -> $OUT/$final (log $logf)"
  start=$(date +%s)
  # The installer's packages come from Fedora's servers during the build, and one refused file ends it. Only then it is built again. Nothing is recorded before a build has succeeded.
  local try
  for try in 1 2 3; do
    rm -rf "$dir"; mkdir -p "$dir"
    rc=0; bib "$type" "$dir" "$cfg" "$@" >"$logf" 2>&1 || rc=$?
    (( rc != 0 && try < 3 )) && grep -qiE "$REFUSED" "$logf" || break
    mv "$logf" "$logf.try$try"; tail -5 "$logf.try$try"
    log "bootc-image-builder $type failed (rc=$rc), try $try of 3: $logf.try$try"; sleep $((try * ${ISO_RETRY_WAIT:-60}))
  done
  if (( rc != 0 )); then
    tail -40 "$logf" | tee "$EVID/bib-$name-FAILED.txt"
    die "bootc-image-builder $type failed (rc=$rc) after $(( $(date +%s) - start ))s"
  fi
  rm -f "$EVID/bib-$name-FAILED.txt"
  [[ -f "$dir/$rel" ]] || die "no $rel produced in $dir"
  mv -f "$dir/$rel" "$OUT/$final"
  if [[ "$name" == iso-interactive ]]; then        # without this Anaconda preselects every disk of the PC (see the script)
    rm -f "$OUT/$final.bib"; mv "$OUT/$final" "$OUT/$final.bib"
    "$REPO/lab/iso-interactive-finish.sh" "$OUT/$final.bib" "$OUT/$final" "${FONTS[@]}" 2>&1 | tee "$EVID/iso-interactive-finish.txt"
    rm -f "$OUT/$final.bib"
  fi
  [[ "$type" != anaconda-iso ]] || check_installer_firmware "$name" "$OUT/$final" "$logf"
  local mf; mf=$(ls "$dir"/manifest-*.json 2>/dev/null | head -1)
  if [[ -n "$mf" ]]; then
    mv -f "$mf" "$OUT/$final.osbuild-manifest.json"
    manifest_summary "$OUT/$final.osbuild-manifest.json" >"$EVID/bib-manifest-summary-$name.txt" 2>&1 || true
  fi
  rm -rf "$dir"
  log "$name done in $(( $(date +%s) - start ))s: $OUT/$final"
  { echo "== $name: bootc-image-builder --type $type, $(( $(date +%s) - start ))s, log $logf"
    grep -E "^(Build|Manifest|Pipeline|Image)|Install finished|Build complete|Results saved" "$logf" | tail -8
    tail -3 "$logf"; } >>"$EVID/bib-build-logs.txt"
  record "$name" "$OUT/$final"
}

FORCE=(); for r in "${FEDORA_REPOS[@]}"; do FORCE+=(--force-repo "$r"); done
echo "# $(date -u +%Y-%m-%dT%H:%M:%SZ) lab/image-iso.sh: $BIB, payload $IMAGE (id $IMAGE_ID, version $VERSION)" >>"$EVID/artifacts.txt"
if (( DO_QCOW )); then
  make_qcow2_cfg
  build_one qcow2-lab qcow2 "$QCOW2_CFG" qcow2/disk.qcow2 "tgos-$VERSION-x86_64-LAB.qcow2"
fi
if (( DO_ISO )); then
  make_interactive_cfg
  build_one iso-interactive anaconda-iso "$INTERACTIVE_CFG" bootiso/install.iso "tgos-$VERSION-x86_64-installer.iso" "${FORCE[@]}"
  verify_installer_rpms
fi
if (( DO_ISO_U )); then
  make_unattended_cfg
  name="tgos-$VERSION"; (( STOCK )) && name="stock-bazzite-$VERSION"
  build_one iso-unattended anaconda-iso "$UNATTENDED_CFG" bootiso/install.iso "$name-x86_64-LAB-unattended.iso" "${FORCE[@]}"
  verify_installer_rpms
fi
( cd "$OUT" && sha256sum tgos-*.iso tgos-*.qcow2 2>/dev/null >SHA256SUMS ) || true
log "done; artifacts in $OUT (SHA256SUMS), summary in $EVID/artifacts.txt"
