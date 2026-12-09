#!/bin/bash
# D4BP-6: what composefs= / composefs.digest= do in the TGOS 0.1.1 initramfs. Runs the image's own bootc initramfs-setup (its --cmdline
# option is meant for tests) in a read-only container without network, on an empty sysroot: it only gets as far as looking for the image.
# usage (tgos-lab, root): bash composefs_word.sh > composefs_word.txt
podman run --rm -i --pull=never --network=none --read-only --tmpfs /tmp:size=1500M localhost/tgos:dev2 bash -s <<'IN'
rpm -q bootc ostree
echo "== the unit, and that the initramfs carries it"
grep -E '^(Condition|After|Before|ExecStart)' /usr/lib/systemd/system/bootc-root-setup.service
lsinitrd /usr/lib/modules/*/initramfs.img 2>/dev/null | grep -E 'bootc-root-setup|bootc/initramfs-setup' | awk '{print $NF, $(NF-2), $(NF-1)}'
D=$(printf '0%.0s' $(seq 128)); mkdir -p /tmp/sysroot
for w in "ostree=/ostree/boot.1/default/x/0" "ostree=/ostree/boot.1/default/x/0 composefs=$D" "ostree=/ostree/boot.1/default/x/0 composefs.digest=$D"; do
  echo "== kernel line: root=UUID=x ${w//$D/<128 hex digits>}"
  /usr/lib/bootc/initramfs-setup --cmdline "root=UUID=x $w" --sysroot /tmp/sysroot setup-root 2>&1 | sed "s/$D/<digest>/g" | grep -vE '^$' | head -8
done
IN
