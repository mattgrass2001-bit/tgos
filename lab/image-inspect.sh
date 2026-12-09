#!/usr/bin/env bash
# Inspect TGOS build artifacts WITHOUT booting them (milestone M4 sanity checks).
#
#   lab/image-inspect.sh iso FILE.iso [NAME] [IMAGE]  El Torito/UEFI boot path, shim/GRUB signatures, kickstarts,
#                                                     embedded payload (= IMAGE?), installer runtime
#   lab/image-inspect.sh qcow2 FILE.qcow2 [NAME]      partitions, BLS entries (protected kargs applied?), GRUB
#                                                     config, ESP (shim/GRUB signatures), kargs.d in the deployment
#
# Output goes to evidence/M4/inspect-<name>.txt. Read-only: ISOs
# are read with xorriso -indev, disk images through a libguestfs appliance with the disk attached read-only, and
# nothing from the artifacts is executed on the lab host.
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
EVID="$REPO/evidence/M4"; mkdir -p "$EVID"
WORK="$LAB_ROOT/build/inspect"; mkdir -p "$WORK"

sigs() {  # sigs FILE...: Authenticode signers of EFI binaries
  local f
  for f in "$@"; do
    [[ -f "$f" ]] || continue
    echo "--- ${f##*/}  sha256 $(sha256sum "$f" | cut -d' ' -f1)"
    sbverify --list "$f" 2>&1 | grep -E "signature [0-9]|subject:|issuer:" | sed 's/^/    /'
  done
}

inspect_iso() {
  local iso="$1" name="${2:-$(basename "$(dirname "$1")")}" image="${3:-}" d
  d="$WORK/iso-$name"
  need xorriso sbverify mdir mcopy
  set +e +o pipefail   # best effort: every probe records its own output, none aborts the report
  rm -rf "$d"; mkdir -p "$d"
  {
    echo "# ISO inspection: $iso ($(date -u +%Y-%m-%dT%H:%M:%SZ), lab/image-inspect.sh, read-only)"
    echo "sha256: $(sha256sum "$iso" | cut -d' ' -f1)"; echo "size:   $(stat -c %s "$iso") bytes"
    echo; echo "## volume descriptor"
    xorriso -indev "$iso" -pvd_info 2>/dev/null | grep -E "Volume Id|Volume Set|Creation Time|Publisher|App Id|System Id" || true
    echo; echo "## El Torito boot catalog (expect a BIOS entry and a UEFI (pltf 0xef) entry)"
    xorriso -indev "$iso" -report_el_torito plain 2>/dev/null
    echo; echo "## system area: MBR/GPT for booting the ISO from a USB stick (EFI System Partition entry = UEFI path)"
    xorriso -indev "$iso" -report_system_area plain 2>/dev/null | head -40
    echo; echo "## top level"
    xorriso -indev "$iso" -ls / 2>/dev/null
    for p in /EFI/BOOT /images /images/pxeboot /boot/grub2; do echo "--- $p"; xorriso -indev "$iso" -lsl "$p" 2>/dev/null; done
    xorriso -osirrox on -indev "$iso" -extract /EFI/BOOT "$d/EFI_BOOT" -extract /images/efiboot.img "$d/efiboot.img" \
      -extract /osbuild.ks "$d/osbuild.ks" -extract /osbuild-base.ks "$d/osbuild-base.ks" \
      -extract /container/index.json "$d/index.json" >/dev/null 2>&1 || true
    chmod -R u+rw "$d"
    echo; echo "## /EFI/BOOT on the ISO 9660 tree: Authenticode signatures (shim: Microsoft UEFI CA; GRUB/MokManager: Fedora)"
    sigs "$d"/EFI_BOOT/*.EFI "$d"/EFI_BOOT/*.efi
    echo; echo "## UEFI El Torito image images/efiboot.img (FAT): what the firmware actually loads from a CD/DVD"
    if [[ -f "$d/efiboot.img" ]]; then
      mdir -/ -i "$d/efiboot.img" ::/ 2>/dev/null | grep -vE "^\s*$|Volume|Directory for|files|bytes free" | head -30
      mkdir -p "$d/efiboot"; mcopy -s -n -i "$d/efiboot.img" ::/EFI "$d/efiboot/" 2>/dev/null; chmod -R u+rw "$d/efiboot"
      sigs "$d"/efiboot/EFI/BOOT/*.EFI "$d"/efiboot/EFI/BOOT/*.efi
      for f in "$d"/efiboot/EFI/BOOT/*.EFI "$d"/efiboot/EFI/BOOT/*.efi; do
        [[ -f "$f" && -f "$d/EFI_BOOT/${f##*/}" ]] || continue
        cmp -s "$f" "$d/EFI_BOOT/${f##*/}" && echo "    ${f##*/}: identical to /EFI/BOOT/${f##*/}" || echo "    ${f##*/}: DIFFERS from /EFI/BOOT/${f##*/}"
      done
    else
      echo "no images/efiboot.img"
    fi
    echo; echo "## GRUB configuration of the UEFI path (/EFI/BOOT/grub.cfg)"
    cat "$d/EFI_BOOT/grub.cfg" 2>/dev/null || echo "(none)"
    echo; echo "## kickstarts on the ISO (inst.ks=...:/osbuild.ks; password hashes redacted)"
    for ks in osbuild.ks osbuild-base.ks; do
      echo "--- /$ks"
      sed -E -e 's/(--password=)[^ ]+/\1<redacted>/' -e 's/(rootpw --iscrypted )[^ ]+/\1<redacted>/' "$d/$ks" 2>/dev/null || echo "(absent)"
    done
    echo; echo "## kickstart validation: osbuild.ks with its %include expanded, parsed by pykickstart ($(rpm -q python3-kickstart))"
    python3 -I - "$d/osbuild-base.ks" "$d/osbuild.ks" <<'PY'
import sys, warnings
from pykickstart.parser import KickstartParser
from pykickstart.version import makeVersion, versionToLongString
base, main = (open(p).read() for p in sys.argv[1:3])
text = main.replace("%include /run/install/repo/osbuild-base.ks", base)
handler = makeVersion()
print("handler:", versionToLongString(handler.version))
with warnings.catch_warnings(record=True) as caught:
    warnings.simplefilter("always")
    try:
        KickstartParser(handler, followIncludes=False).readKickstartFromString(text)
        print("parse: OK")
    except Exception as exc:  # any parse error fails the check
        print("parse: ERROR", type(exc).__name__, exc)
for w in caught:
    print("warning:", w.message)
seen = [name for name, cmd in sorted(handler.commands.items()) if getattr(cmd, "seen", False)]
print("commands:", " ".join(seen))
print("%post scripts:", sum(1 for s in handler.scripts if s.type == 1), "| interactive (no storage/user commands):",
      not any(n in seen for n in ("autopart", "part", "clearpart", "user", "rootpw")) or "no")
PY
    echo; echo "## embedded payload container (/container, OCI layout written by skopeo)"
    xorriso -indev "$iso" -du /container 2>/dev/null | tail -1
    if [[ -f "$d/index.json" ]]; then
      cat "$d/index.json"; echo
      local mdig cdig
      mdig=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["manifests"][0]["digest"])' "$d/index.json")
      xorriso -osirrox on -indev "$iso" -extract "/container/blobs/sha256/${mdig#sha256:}" "$d/manifest.json" >/dev/null 2>&1
      chmod u+rw "$d/manifest.json"
      cdig=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["config"]["digest"])' "$d/manifest.json")
      echo "manifest $mdig: config $cdig, $(python3 -c 'import json,sys; print(len(json.load(open(sys.argv[1]))["layers"]))' "$d/manifest.json") layers"
      if [[ -n "$image" ]]; then
        local iid; iid=$(podman image inspect "$image" --format '{{.Id}}' 2>/dev/null)
        if [[ "sha256:$iid" == "$cdig" ]]; then echo "payload config digest == image id of $image ($iid): the ISO embeds exactly that image"
        else echo "payload config digest $cdig != image id of $image (${iid:-not found})"; fi
      fi
    fi
    echo; echo "## installer runtime"
    xorriso -indev "$iso" -lsl /images/install.img /images/pxeboot/vmlinuz /images/pxeboot/initrd.img 2>/dev/null
    xorriso -osirrox on -indev "$iso" -extract /.discinfo "$d/discinfo" >/dev/null 2>&1 && { chmod u+rw "$d/discinfo"; echo "--- .discinfo"; cat "$d/discinfo"; }
  } >"$EVID/inspect-$name.txt" 2>&1
  log "ISO report: $EVID/inspect-$name.txt"
}

inspect_qcow2() {
  local img="$1" name="${2:-qcow2}" d="$WORK/qcow2-${2:-qcow2}" fs bootdev espdev rootdev rootopt dep
  need guestfish qemu-img sbverify
  export LIBGUESTFS_BACKEND=direct
  set +e +o pipefail   # best effort: every probe records its own output, none aborts the report
  rm -rf "$d"; mkdir -p "$d/boot" "$d/esp" "$d/deploy"
  fs=$(guestfish --ro -a "$img" -- run : list-filesystems 2>&1)
  bootdev=$(awk -F': ' '$2=="ext4"{print $1; exit}' <<<"$fs")
  espdev=$(awk -F': ' '$2=="vfat"{print $1; exit}' <<<"$fs")
  rootdev=$(awk -F': ' '$2=="btrfs" && $1 !~ /^btrfsvol:/ {print $1; exit}' <<<"$fs")
  [[ -n "$rootdev" ]] || rootdev=$(awk -F': ' '$2=="xfs"||($2=="ext4" && $1!="'"$bootdev"'"){print $1; exit}' <<<"$fs")
  rootopt=ro; grep -q "^btrfsvol:$rootdev/root:" <<<"$fs" && rootopt=ro,subvol=root
  local loaderlink; loaderlink=$(guestfish --ro -a "$img" -- run : mount-ro "$bootdev" / : readlink /loader 2>/dev/null || echo loader)
  guestfish --ro -a "$img" >"$d/guestfish.log" 2>&1 <<EOF
run
mount-ro $bootdev /
$([[ "$loaderlink" == loader ]] && echo "-copy-out /loader $d/boot")
-copy-out /loader.0 $d/boot
-copy-out /loader.1 $d/boot
-copy-out /grub2 $d/boot
umount /
mount-ro $espdev /
-copy-out /EFI $d/esp
umount /
mount-options $rootopt $rootdev /
-glob copy-out /ostree/deploy/*/deploy/*.0/usr/lib/bootc/kargs.d $d/deploy
-glob copy-out /ostree/deploy/*/deploy/*.0/usr/lib/os-release $d/deploy
-glob copy-out /ostree/deploy/*/deploy/*.0/etc/fstab $d/deploy
-glob copy-out /ostree/deploy/*/deploy/*.0.origin $d/deploy
EOF
  local deplist; deplist=$(guestfish --ro -a "$img" -- run : mount-options "$rootopt" "$rootdev" / : glob ls /ostree/deploy/*/deploy/ 2>&1)
  chmod -R u+rw "$d"
  [[ "$loaderlink" == loader || -e "$d/boot/loader" ]] || ln -sfn "$loaderlink" "$d/boot/loader"   # recreate the symlink in the copy
  {
    echo "# qcow2 inspection: $img ($(date -u +%Y-%m-%dT%H:%M:%SZ), lab/image-inspect.sh, libguestfs read-only)"
    echo "sha256: $(sha256sum "$img" | cut -d' ' -f1)"
    qemu-img info "$img" | grep -E "file format|virtual size|disk size"
    echo; echo "## filesystems"; echo "$fs"
    echo "boot=$bootdev esp=$espdev root=$rootdev ($rootopt)"
    echo; echo "## /boot: BLS entries as GRUB will read them (/boot/loader -> $loaderlink)"
    ls -la "$d/boot"
    local entries; entries=$(ls "$d/boot/$loaderlink"/entries/*.conf 2>/dev/null)
    for f in $entries; do echo "--- ${f#$d/}"; cat "$f"; done
    echo; echo "## protected parameters (from the deployment's own kargs.d) on the default entry (highest BLS version = first GRUB entry)"
    local def opts k expected
    def=$(for f in $entries; do printf '%s %s\n' "$(sed -n 's/^version //p' "$f")" "$f"; done | sort -V | tail -1 | cut -d' ' -f2)
    opts=" $(sed -n 's/^options //p' "$def") "
    expected=$(python3 -I -c 'import glob, sys, tomllib
for f in sorted(glob.glob(sys.argv[1] + "/*.toml")):
    for k in tomllib.load(open(f, "rb")).get("kargs", []):
        print("\n".join(k.split()))' "$d/deploy/kargs.d")
    echo "default entry: ${def#$d/}"
    [[ -n "$expected" ]] || echo "  NO kargs.d parameters found in the deployment"
    for k in $expected; do
      if [[ "$opts" == *" $k "* ]]; then echo "  present: $k"; else echo "  MISSING: $k"; fi
    done
    echo; echo "## GRUB (bootupd static config on /boot)"
    ls -la "$d/boot/grub2" 2>&1 | head -20
    echo "--- grub2/grub.cfg"; cat "$d/boot/grub2/grub.cfg" 2>/dev/null
    echo "--- grub2/custom.cfg"; cat "$d/boot/grub2/custom.cfg" 2>/dev/null || echo "(absent: generated by tgos-bootentries.service at first boot)"
    echo "--- grub2/grubenv"; tr -d '#' <"$d/boot/grub2/grubenv" 2>/dev/null; echo
    echo "--- grub2/bootuuid.cfg"; cat "$d/boot/grub2/bootuuid.cfg" 2>/dev/null
    echo; echo "## ESP"
    (cd "$d/esp" && find . -type f | sort)
    echo "--- EFI/*/grub.cfg"; cat "$d"/esp/EFI/*/grub.cfg 2>/dev/null
    sigs "$d"/esp/EFI/BOOT/*.EFI "$d"/esp/EFI/BOOT/*.efi "$d"/esp/EFI/fedora/*.efi
    echo; echo "## root filesystem: deployment(s), kargs.d, os-release, fstab, origin"
    echo "$deplist"
    echo "--- kargs.d"; cat "$d"/deploy/kargs.d/*.toml 2>/dev/null
    echo "--- os-release"; grep -E "^(NAME|ID|ID_LIKE|IMAGE_ID|IMAGE_VERSION|VERSION|PRETTY_NAME)=" "$d/deploy/os-release" 2>/dev/null
    echo "--- etc/fstab"; cat "$d/deploy/fstab" 2>/dev/null
    echo "--- deployment .origin"; cat "$d"/deploy/*.origin 2>/dev/null
    echo; echo "## guestfish log"; grep -vE "^\s*$" "$d/guestfish.log" | head -20
  } >"$EVID/inspect-$name.txt" 2>&1
  log "qcow2 report: $EVID/inspect-$name.txt"
}

case "${1:-}" in
  iso) inspect_iso "${2:?iso file}" "${3:-}" "${4:-}" ;;
  qcow2) inspect_qcow2 "${2:?qcow2 file}" "${3:-}" ;;
  *) sed -n '2,12p' "$0"; exit 2 ;;
esac
