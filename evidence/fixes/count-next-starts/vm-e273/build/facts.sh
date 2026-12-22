echo "initramfs-tgos.txt: $(tail -n 1 /usr/share/tgos/build/initramfs-tgos.txt)"; sha256sum /usr/lib/modules/*/initramfs.img
echo "## versions"; rpm -q tuned bootc ostree rpm-ostree greenboot smartmontools; grep -E '^(VERSION|OSTREE_VERSION)=' /usr/lib/os-release
echo "## 99tgos-pin in the image"; ls /usr/lib/dracut/modules.d/99tgos-pin/
echo "## the initramfs's TGOS units (lsinitrd)"; lsinitrd /usr/lib/modules/*/initramfs.img 2>/dev/null | grep -E "tgos|crash-reboot|99-tgos" | awk '{print $NF}' | sort | head -40
