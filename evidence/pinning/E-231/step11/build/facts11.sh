echo "initramfs-tgos.txt: $(tail -n 1 /usr/share/tgos/build/initramfs-tgos.txt)"; sha256sum /usr/lib/modules/*/initramfs.img; cat /usr/lib/ostree/prepare-root.conf
echo "## the migration's units"; cat /usr/lib/systemd/system/tgos-verity-migrate.timer; grep -vE '^#' /usr/lib/systemd/system/tgos-verity-migrate.service
ls -l /usr/lib/systemd/system/timers.target.wants/tgos-verity-migrate.timer; echo "links from multi-user.target.wants: $(ls /usr/lib/systemd/system/multi-user.target.wants/ | grep -c tgos-verity-migrate)"
echo "## versions"; rpm -q tuned tuned-ppd bootc ostree rpm-ostree greenboot; command -v powerprofilesctl; rpm -qf "$(command -v powerprofilesctl)" 2>/dev/null
grep -E '^(VERSION|IMAGE_VERSION|OSTREE_VERSION)=' /usr/lib/os-release
echo "## the largest regular files under /usr (for the read test)"; find /usr -xdev -type f -size +150M -printf '%s %p\n' 2>/dev/null | sort -rn | head -6
