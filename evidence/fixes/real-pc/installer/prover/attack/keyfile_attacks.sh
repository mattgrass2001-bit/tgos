#!/usr/bin/env bash
# Runs the key-file %post of image/installer/interactive.ks against a real FAT32 file system (fusefat), in several states of the EFI partition.
set -u
NEW=new; A=attack; M=mnt/esp; IMG=esp.img
SCRIPT=$(awk '/^%post --log=\/root\/tgos-ks-key-file.log/{f=1;next} f&&/^%end/{exit} f' "$NEW/image/installer/interactive.ks")
KEYDIR=$A/keydir; mkdir -p "$KEYDIR"; head -c 1466 /dev/urandom >"$KEYDIR/akmods-ublue.der"
run() { # run NAME: the section with /boot/efi -> $M and the key -> $KEYDIR
  local s=${SCRIPT//\/etc\/pki\/akmods\/certs/$KEYDIR}; s=${s//\/boot\/efi/$M}
  bash --posix -c "$s"; echo "  exit=$?"
}
fresh() { # fresh SIZE_MB: a FAT32 ESP with a stand-in for Windows' boot files
  mountpoint -q "$M" && fusermount -u "$M"; rm -f "$IMG"; truncate -s "${1}M" "$IMG"; mkfs.vfat -F 32 -S 512 -s 1 -n ESP "$IMG" >/dev/null
  mmd -i "$IMG" ::/EFI ::/EFI/Microsoft ::/EFI/Microsoft/Boot ::/EFI/Boot
  head -c 2000000 /dev/urandom >"$A/bootmgfw.efi"; mcopy -i "$IMG" "$A/bootmgfw.efi" ::/EFI/Microsoft/Boot/bootmgfw.efi; mcopy -i "$IMG" "$A/bootmgfw.efi" ::/EFI/Boot/bootx64.efi
}
mnt() { fusefat -o "${1:-rw+}" "$IMG" "$M" >/dev/null 2>&1; }
windows_sum() { (cd "$M" && find EFI -type f -exec sha256sum {} + | sort); }
show() { echo "  files at the top: $(cd "$M" && ls -A | tr '\n' ' ')"; [[ -f "$M/TGOS-KERNEL-KEY.cer" ]] && { cmp -s "$M/TGOS-KERNEL-KEY.cer" "$KEYDIR/akmods-ublue.der" && echo "  key file: the right key" || echo "  key file: NOT the key"; }; echo "  free: $(df -B1 --output=avail "$M" | tail -1) bytes"; }

echo "=== 1: a FAT32 ESP with Windows' files, no key file yet"
fresh 34; mnt; before=$(windows_sum); run; show; [[ "$(windows_sum)" == "$before" ]] && echo "  Windows' files: unchanged" || echo "  Windows' files: CHANGED"
echo "=== 1b: the same again (the right file is there)"
run; show
echo "=== 2: nearly full ESP, an OLD different key file on it"
fresh 34; mnt; head -c 100 /dev/urandom >"$M/TGOS-KERNEL-KEY.cer"; fill=$(( $(df -B1 --output=avail "$M" | tail -1) - 512 )); head -c "$fill" /dev/zero >"$M/filler.bin" 2>/dev/null; sync; before=$(windows_sum); show; run; show; [[ "$(windows_sum)" == "$before" ]] && echo "  Windows' files: unchanged" || echo "  Windows' files: CHANGED"
echo "=== 3: completely full ESP, no key file"
fresh 34; mnt; head -c 999999999 /dev/zero >"$M/filler.bin" 2>/dev/null; sync; before=$(windows_sum); run; show; [[ "$(windows_sum)" == "$before" ]] && echo "  Windows' files: unchanged" || echo "  Windows' files: CHANGED"
echo "=== 4: read-only ESP"
fresh 34; mountpoint -q "$M" || true; mnt ro; run; show
echo "=== 5: a folder with the name of the temporary file"
fresh 34; mnt; mkdir "$M/TGOS-KERNEL-KEY.cer.new"; run; show; ls -la "$M/TGOS-KERNEL-KEY.cer.new" "$M/TGOS-KERNEL-KEY.cer" 2>&1 | sed 's/^/  /'
echo "=== 6: a folder with the name of the key file"
fresh 34; mnt; mkdir "$M/TGOS-KERNEL-KEY.cer"; run; show; ls -la "$M/TGOS-KERNEL-KEY.cer" 2>&1 | sed 's/^/  /'
echo "=== 7: the name in lower case, another content"
fresh 34; mnt; head -c 77 /dev/urandom >"$M/tgos-kernel-key.cer"; run; show
echo "=== 8: /boot/efi not mounted (folder only)"
mountpoint -q "$M" && fusermount -u "$M"; run; ls -A "$M"
mountpoint -q "$M" && fusermount -u "$M"; true
