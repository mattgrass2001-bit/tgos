#!/bin/bash
# Check 5: every place in the bases that puts words on the kernel command line or acts like one: bootc kargs.d and install
# config, kernel-install cmdline files, GRUB defaults, and the initramfs (dracut's /etc/cmdline.d is read like the command line
# but is not on it, so it is not measured into PCR 8). Plus the programs that change kernel parameters.
source "$(dirname "$0")/common.sh"
mount_all; trap umount_all EXIT
legend
I="$W/initramfs"; mkdir -p "$I"
for n in "${NAMES[@]}"; do
  R=${MNT[$n]}; v=$(kver "$n")
  echo
  echo "=================== $n"
  for d in usr/lib/bootc/kargs.d usr/lib/bootc/install etc/bootc usr/lib/bootc; do
    if [ -d "$R/$d" ]; then
      echo "--- $d:"; ( cd "$R/$d" && find . -maxdepth 1 -mindepth 1 -printf '  %M %s %p\n' | sort -k3 )
      for f in "$R/$d"/*.toml; do [ -f "$f" ] && { echo "  >>> $d/${f##*/} (sha256 $(sha256sum < "$f" | cut -c1-16))"; sed 's/^/  | /' "$f"; }; done
    else echo "--- $d: absent"; fi
  done
  for f in usr/lib/kernel/cmdline etc/kernel/cmdline etc/default/grub usr/lib/kernel/install.conf etc/kernel/install.conf etc/kernel/cmdline.d; do
    [ -e "$R/$f" ] && { echo "--- $f: PRESENT"; sed 's/^/  | /' "$R/$f" 2>/dev/null | head -20; } || echo "--- $f: absent"
  done
  echo "--- usr/lib/ostree/prepare-root.conf"; sed 's/^/  | /' "$R/usr/lib/ostree/prepare-root.conf" 2>/dev/null || echo "  absent"
  echo "--- initramfs: usr/lib/modules/$v/initramfs.img ($(stat -c %s "$R/usr/lib/modules/$v/initramfs.img") bytes, sha256 $(sha256sum < "$R/usr/lib/modules/$v/initramfs.img" | cut -c1-16))"
  lsinitrd "$R/usr/lib/modules/$v/initramfs.img" > "$I/$n.lsinitrd" 2>&1 || true
  sed -n '1,/^=*$/p' "$I/$n.lsinitrd" | head -12 | tidy | sed 's/^/  /'
  awk '/^dracut modules:/{f=1;next} /^=+$/{if(f)exit} f' "$I/$n.lsinitrd" > "$I/$n.modules"
  echo "  dracut modules: $(wc -l < "$I/$n.modules"): $(tr '\n' ' ' < "$I/$n.modules")"
  awk '$1 ~ /^[-dlcbps][rwx-]{9}/ {print $NF}' "$I/$n.lsinitrd" | sed 's#^\./##' | sort > "$I/$n.files"
  # symlinks print 'a -> b': keep the link name instead
  awk '$1 ~ /^l/ {for(i=1;i<=NF;i++) if($i=="->") print $(i-1)}' "$I/$n.lsinitrd" | sed 's#^\./##' | sort >> "$I/$n.files"; sort -u -o "$I/$n.files" "$I/$n.files"
  echo "  files: $(wc -l < "$I/$n.files")"
  echo "  etc/cmdline.d and other command-line sources in the initramfs:"
  grep -E '(^|/)etc/cmdline\.d|etc/cmdline$|/etc/kernel/cmdline|bootconfig' "$I/$n.files" | sed 's/^/    /' || echo "    (none)"
  for f in $(grep -E '^etc/cmdline\.d/.+' "$I/$n.files" || true); do
    echo "    >>> $f"; lsinitrd -f "$f" "$R/usr/lib/modules/$v/initramfs.img" 2>&1 | sed 's/^/    | /'
  done
  echo "  plymouth in the initramfs: $(grep -c plymouth "$I/$n.files" || true) paths; theme: $(lsinitrd -f etc/plymouth/plymouthd.conf "$R/usr/lib/modules/$v/initramfs.img" 2>/dev/null | grep -E '^Theme' || echo '(no etc/plymouth/plymouthd.conf)')"
done
echo
echo "=================== initramfs old -> new"
for p in "old-desktop new-desktop" "old-nvidia new-nvidia" "new-desktop new-nvidia"; do set -- $p
  echo "--- <$1> -> <$2>: dracut modules"; diff "$I/$1.modules" "$I/$2.modules" | sed 's/^/    /' || true
  echo "--- <$1> -> <$2>: file names (only removed/added)"; diff "$I/$1.files" "$I/$2.files" | grep -E '^[<>]' | sed 's/^/    /' | head -60 || true
  echo "    ($(diff "$I/$1.files" "$I/$2.files" | grep -cE '^[<>]' || true) lines)"
done
echo
echo "=================== programs that change kernel parameters (text files that name the commands)"
PAT='rpm-ostree kargs|bootc kargs|ostree admin kargs|ostree admin instutil set-kargs|grubby|kernelstub|--append-if-missing|--delete-if-present|grub2-editenv'
for n in "${NAMES[@]}"; do
  ( cd "${MNT[$n]}" && grep -rlIE "$PAT" usr/bin usr/sbin usr/libexec usr/lib/systemd usr/lib/udev usr/share/ublue-os usr/share/yafti usr/lib/bootc usr/lib/ostree usr/lib/dracut etc 2>/dev/null | sort ) > "$W/kwriters-$n.txt" || true
  echo "--- $n: $(wc -l < "$W/kwriters-$n.txt") files"; sed 's/^/    /' "$W/kwriters-$n.txt"
done
for p in "old-desktop new-desktop" "old-nvidia new-nvidia"; do set -- $p
  echo "--- <$1> -> <$2>: changed files among them"
  for f in $(sort -u "$W/kwriters-$1.txt" "$W/kwriters-$2.txt"); do
    if ! cmp -s "${MNT[$1]}/$f" "${MNT[$2]}/$f"; then echo "    CHANGED $f"; fi
  done
done
echo
echo "=================== the new check-anticheat recipe (new desktop), complete"
F="${MNT[new-desktop]}/usr/share/ublue-os/just/96-bazzite-anticheat.just"
echo "file sha256 $(sha256sum < "$F" | cut -c1-16), $(wc -l < "$F") lines"
cat -n "$F" | sed 's/^/  /'
echo "--- diff old -> new"; diff -u "${MNT[old-desktop]}/usr/share/ublue-os/just/96-bazzite-anticheat.just" "$F" | tidy | head -40 | sed 's/^/  /' || true
echo "=== done $(date -u +%H:%M:%SZ)"
