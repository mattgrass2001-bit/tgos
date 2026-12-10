#!/bin/bash
# Check 6b (differences the comparison may have missed): image content that TGOS's runtime checks depend on.
#  1. the command-line keys the user space reads (round 4c method, userspace_keys_in_image.py, in a read-only container without network)
#  2. sysctl.d / tmpfiles.d / udev rules that set a sysctl TGOS measures, or an IOMMU group type
#  3. units: what is enabled, what starts early (DefaultDependencies=no), the display manager (new mddm preset), plymouth's quit units
#  4. greenboot (0.16.4 -> 0.16.6), modprobe.d (new hid-logitech-dd.conf)
source "$(dirname "$0")/common.sh"
mount_all; trap umount_all EXIT
legend
U="$W/userspace"; mkdir -p "$U"
echo
echo "=== 1. user-space command-line keys (evidence/fixes/round4c/engineer/userspace_keys_in_image.py, as userspace_keys.sh runs it)"
for n in old-desktop new-desktop old-nvidia new-nvidia; do
  podman run --rm -i --pull=never --network=none --read-only --tmpfs /tmp:size=2000M \
    -v "$REPO/evidence/fixes/round4c/engineer/userspace_keys_in_image.py:/mnt/keys.py:ro" "${REF[$n]}" bash -s > "$U/keys-$n.txt" 2> "$U/keys-$n.err" <<'IN' || echo "  $n: exit status $?"
set -eu
echo "# $(rpm -q systemd dracut ostree bootc | tr '\n' ' ')"
command -v objdump >/dev/null && echo "# objdump: $(objdump --version | head -1)" || echo "# objdump: ABSENT"
mkdir /tmp/r; cd /tmp/r
/usr/lib/dracut/skipcpio /usr/lib/modules/*/initramfs.img | zstd -dc 2>/dev/null | cpio -idm --quiet --no-absolute-filenames \
  'usr/lib/dracut*' 'var/lib/dracut/*' 'usr/bin/*' 'usr/sbin/*' 'usr/lib/systemd/*' 'etc/*' 'usr/lib/udev/*' 'usr/lib/bootc/*' 'usr/lib/ostree/*' 'init' 2>/dev/null || true
cd /; python3 -I /mnt/keys.py /tmp/r
IN
  echo "  $n: $(grep -vc '^#' "$U/keys-$n.txt") keys; $(grep '^#' "$U/keys-$n.txt" | tr '\n' ' ')"
done
C="$REPO/evidence/fixes/round4c/engineer/userspace_keys.txt"
echo "  committed round 4c list (TGOS 0.1.1 image): $(grep -vc '^#' "$C") keys"
echo "  old desktop base vs. the committed list (key names only):"; diff <(grep -v '^#' "$C" | cut -f1 | sort -u) <(grep -v '^#' "$U/keys-old-desktop.txt" | cut -f1 | sort -u) | sed 's/^/    /' || true
for p in "old-desktop new-desktop" "old-nvidia new-nvidia"; do set -- $p
  echo "  <$1> -> <$2> (key names):"; diff <(grep -v '^#' "$U/keys-$1.txt" | cut -f1 | sort -u) <(grep -v '^#' "$U/keys-$2.txt" | cut -f1 | sort -u) | sed 's/^/    /' || echo "    (none)"
  echo "  <$1> -> <$2> (key and where):"; diff <(grep -v '^#' "$U/keys-$1.txt" | sort) <(grep -v '^#' "$U/keys-$2.txt" | sort) | sed 's/^/    /' | head -30 || true
done
F=$(ls "$REPO"/tests/fixtures/kernel/userspace-keys-*.tsv)
echo "  keys of the new desktop base that the fixture ${F##*/} does not name, with where they were found:"
for k in $(comm -13 <(grep -v '^#' "$F" | cut -f1 | sort -u) <(grep -v '^#' "$U/keys-new-desktop.txt" | cut -f1 | sort -u)); do
  grep -P "^\Q$k\E\t" "$U/keys-new-desktop.txt" | sed 's/^/    /'
done
echo "  the fixture's own rows for virtio and its header:"; { grep -n '^#' "$F" | head -3; grep -n 'virtio' "$F" || echo "    (no virtio row)"; } | sed 's/^/    /'
echo "  which files of the new desktop base hold the string virtio_mmio.device (usr/lib/systemd, usr/bin, usr/libexec):"
( cd "${MNT[new-desktop]}" && grep -rlaF 'virtio_mmio.device' usr/lib/systemd usr/bin usr/libexec usr/lib64/systemd 2>/dev/null || true ) | sed 's/^/    new: /'
( cd "${MNT[old-desktop]}" && grep -rlaF 'virtio_mmio.device' usr/lib/systemd usr/bin usr/libexec usr/lib64/systemd 2>/dev/null || true ) | sed 's/^/    old: /'
echo
echo "=== 2. files that set a sysctl TGOS measures, or write an IOMMU group type"
PAT='ptrace_scope|kptr_restrict|dmesg_restrict|unprivileged_bpf_disabled|perf_event_paranoid|kexec_load_disabled|randomize_va_space|ldisc_autoload|iommu_groups|/type'
for n in "${NAMES[@]}"; do
  echo "--- $n"
  ( cd "${MNT[$n]}" && grep -rnIE "$PAT" usr/lib/sysctl.d etc/sysctl.d etc/sysctl.conf usr/lib/tmpfiles.d etc/tmpfiles.d usr/lib/udev/rules.d etc/udev/rules.d 2>/dev/null | grep -vE '^[^:]+:[0-9]+:\s*#' ) | sed 's/^/    /' || echo "    (none)"
done
for p in "old-desktop new-desktop" "old-nvidia new-nvidia"; do set -- $p
  for d in usr/lib/sysctl.d etc/sysctl.d usr/lib/tmpfiles.d etc/tmpfiles.d usr/lib/udev/rules.d etc/udev/rules.d usr/lib/modprobe.d etc/modprobe.d usr/lib/modules-load.d etc/modules-load.d; do
    rc=0; out=$(diff -rq --no-dereference "${MNT[$1]}/$d" "${MNT[$2]}/$d" 2>&1) || rc=$?
    [ $rc -eq 0 ] && echo "  $d <$1> -> <$2>: same" || { echo "  $d <$1> -> <$2>: DIFFERENT"; printf '%s\n' "$out" | tidy | sed 's/^/    /'; }
  done
done
echo "  the new and changed udev rules (new desktop): every line that runs a program, sets permissions or starts a unit"
for f in 65-integration.rules 70-logitech-trueforce.rules 71-logi-ffb-uhid.rules 72-logitech-g923-rebind.rules 73-logitech-xbox-modeswitch.rules; do
  echo "    --- usr/lib/udev/rules.d/$f ($(rpm --root "${MNT[new-desktop]}" -qf "/usr/lib/udev/rules.d/$f" 2>/dev/null || echo 'owner unknown'))"
  grep -nE 'RUN|MODE|GROUP|OWNER|TAG|SYSTEMD_WANTS|ENV\{SYSTEMD|PROGRAM|IMPORT|uaccess' "${MNT[new-desktop]}/usr/lib/udev/rules.d/$f" | sed 's/^/      /' || echo "      (none)"
done
echo "    --- 65-integration.rules old -> new:"; diff "${MNT[old-desktop]}/usr/lib/udev/rules.d/65-integration.rules" "${MNT[new-desktop]}/usr/lib/udev/rules.d/65-integration.rules" | sed 's/^/      /' | head -20 || true
echo "  new etc/modprobe.d/hid-logitech-dd.conf:"; sed 's/^/    | /' "${MNT[new-desktop]}/etc/modprobe.d/hid-logitech-dd.conf" 2>/dev/null || echo "    absent"
echo "  'install' or 'remove' directives (run a command when a module loads) in any modprobe.d, new bases:"
( cd "${MNT[new-nvidia]}" && grep -rnE '^\s*(install|remove)\s' usr/lib/modprobe.d etc/modprobe.d 2>/dev/null ) | sed 's/^/    /' || echo "    (none)"
echo
echo "=== 3. units"
units() {  # every unit file name with sha256, and every enablement link
  ( cd "$1" && for d in usr/lib/systemd/system etc/systemd/system; do find "$d" -maxdepth 1 -type f -printf '%f\n' 2>/dev/null || true; done | sort -u ) > "$2.files"
  ( cd "$1" && { find usr/lib/systemd/system etc/systemd/system -mindepth 2 -maxdepth 2 \( -path '*.wants/*' -o -path '*.requires/*' \) 2>/dev/null || true; } | sort ) > "$2.links"
  ( cd "$1" && for d in usr/lib/systemd/system etc/systemd/system; do grep -lE '^\s*DefaultDependencies\s*=\s*no' "$d"/*.service 2>/dev/null || true; done | sort ) > "$2.early"
}
for n in "${NAMES[@]}"; do units "${MNT[$n]}" "$W/units-$n"; done
for p in "old-desktop new-desktop" "old-nvidia new-nvidia"; do set -- $p
  echo "--- <$1> -> <$2>: unit files"; diff "$W/units-$1.files" "$W/units-$2.files" | grep -E '^[<>]' | sed 's/^/    /' || echo "    (none)"
  echo "--- <$1> -> <$2>: enablement links (*.wants, *.requires)"; diff "$W/units-$1.links" "$W/units-$2.links" | grep -E '^[<>]' | sed 's/^/    /' || echo "    (none)"
  echo "--- <$1> -> <$2>: services with DefaultDependencies=no (can start before sysinit.target)"; diff "$W/units-$1.early" "$W/units-$2.early" | grep -E '^[<>]' | sed 's/^/    /' || echo "    (none)"
  echo "--- <$1> -> <$2>: changed content of the early services that exist in both"
  for f in $(comm -12 "$W/units-$1.early" "$W/units-$2.early"); do cmp -s "${MNT[$1]}/$f" "${MNT[$2]}/$f" || echo "    CHANGED $f"; done
done
R=${MNT[new-desktop]}; O=${MNT[old-desktop]}
echo "--- presets that name a display manager, old -> new"
diff <(cd "$O" && grep -rn 'display\|sddm\|mddm\|gdm\|plasmalogin' usr/lib/systemd/system-preset etc/systemd/system-preset 2>/dev/null) <(cd "$R" && grep -rn 'display\|sddm\|mddm\|gdm\|plasmalogin' usr/lib/systemd/system-preset etc/systemd/system-preset 2>/dev/null) | sed 's/^/    /' || true
echo "--- display-manager.service in each image:"
for n in "${NAMES[@]}"; do printf '    %-12s %s\n' "$n" "$(cd "${MNT[$n]}" && for f in etc/systemd/system/display-manager.service usr/lib/systemd/system/display-manager.service; do [ -L "$f" ] && echo "$f -> $(readlink "$f")"; done | tr '\n' ' ')"; done
echo "--- mddm.service in the new desktop base:"
f=$(cd "$R" && { ls usr/lib/systemd/system/mddm.service etc/systemd/system/mddm.service usr/lib/systemd/user/mddm.service 2>/dev/null || true; } | head -1)
if [ -n "$f" ]; then sed 's/^/    | /' "$R/$f"; else echo "    no mddm.service unit file in usr/lib/systemd/system, etc/systemd/system or usr/lib/systemd/user"; fi
echo "    files named *mddm* anywhere under usr and etc: $(cd "$R" && { find usr etc -name '*mddm*' 2>/dev/null || true; } | head -5 | tr '\n' ' ')"
podman run --rm --pull=never --network=none --entrypoint /bin/bash "$NEW_DESKTOP" -c 'rpm -qf /usr/lib/systemd/system/mddm.service /usr/lib/systemd/system-preset/85-display-manager.preset 2>&1; rpm -q --qf "%{NAME} %{VERSION}-%{RELEASE}\n" sddm plasma-login-manager 2>&1; true' | sed 's/^/    rpm: /'
echo "--- plymouth's quit units and who orders after them (new desktop):"
for u in plymouth-quit.service plymouth-quit-wait.service; do echo "    $u: $(grep -hE '^(After|Before|WantedBy|ExecStart)=' "$R/usr/lib/systemd/system/$u" | tr '\n' ' ')"; done
( cd "$R" && grep -lE 'plymouth-quit' usr/lib/systemd/system/*.service 2>/dev/null | sed 's/^/    names plymouth-quit: /' )
for p in "old-desktop new-desktop"; do set -- $p
  for u in plymouth-quit.service plymouth-quit-wait.service plymouth-start.service sddm.service mddm.service; do
    a="${MNT[$1]}/usr/lib/systemd/system/$u"; b="${MNT[$2]}/usr/lib/systemd/system/$u"
    if [ -e "$a" ] || [ -e "$b" ]; then cmp -s "$a" "$b" && echo "    $u: same" || echo "    $u: DIFFERENT or only in one"; fi
  done
done
echo
echo "=== 4. greenboot"
for n in old-desktop new-desktop; do
  podman run --rm --pull=never --network=none --entrypoint /bin/bash "${REF[$n]}" -c 'rpm -q greenboot; rpm -ql greenboot' > "$W/greenboot-$n.txt" 2>&1 || true
done
echo "--- files old -> new:"; diff "$W/greenboot-old-desktop.txt" "$W/greenboot-new-desktop.txt" | sed 's/^/    /' || true
podman run --rm --pull=never --network=none --entrypoint /bin/bash "$NEW_DESKTOP" -c 'rpm -q --changelog greenboot | head -20' | sed 's/^/    changelog: /'
echo "--- greenboot units enabled (links), new desktop:"; grep -i greenboot "$W/units-new-desktop.links" | sed 's/^/    /' || echo "    (none)"
for u in $(grep -E '/(greenboot|redboot)[^/]*\.service$' "$W/greenboot-new-desktop.txt" | xargs -n1 basename 2>/dev/null | sort -u); do
  cmp -s "${MNT[old-desktop]}/usr/lib/systemd/system/$u" "${MNT[new-desktop]}/usr/lib/systemd/system/$u" && s=same || s=DIFFERENT
  echo "    $u: $s; ExecStart: $(grep -h '^ExecStart' "${MNT[new-desktop]}/usr/lib/systemd/system/$u" | tr '\n' ' ')"
done
echo "--- strings in the greenboot binaries that name rollback commands (new desktop):"
for b in $(grep -E '^/usr/(bin|libexec)/' "$W/greenboot-new-desktop.txt"); do
  [ -f "$R$b" ] && echo "    $b: $(strings -n 6 "$R$b" | grep -oE '(rpm-ostree|bootc) (rollback|rebase|switch|upgrade)|grub2-editenv[^"]{0,40}' | sort -u | tr '\n' ';')"
done
echo "=== done $(date -u +%H:%M:%SZ)"
