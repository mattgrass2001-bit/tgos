#!/bin/bash
# tgos-labels with the base's own find, stat and restorecon, and its own list of labels (KI-605, E-991). As root, in the repository: labels.sh BASE, the base's files unpacked (tools/unpack-base.py).
# The machine was a cloud container whose kernel has no SELinux. So two functions of libselinux are replaced to say that it is on, and a file without a label has the word that the kernel
# gives for one, unlabeled_t, written down. What the labels let a program do is not shown here: that is the case of the lab.
set -e
at=$(mktemp -d); mkdir "$at"/{layer,pc}
mount -t tmpfs none "$at/layer"; mkdir "$at"/layer/{up,work}
mount -t overlay none -o "lowerdir=$1,upperdir=$at/layer/up,workdir=$at/layer/work" "$at/pc"; mount -t proc none "$at/pc/proc"
trap 'umount "$at/pc/proc" "$at/pc" "$at/layer"; rm -r "$at"' EXIT
printf 'int is_selinux_enabled(void) { return 1; }\nint security_getenforce(void) { return 1; }\n' >"$at/on.c"; gcc -shared -fPIC -o "$at/pc/usr/lib64/on.so" "$at/on.c"
cp image/files/usr/libexec/tgos/tgos-labels "$at/pc/usr/libexec/"
file() {                                                    # file LABEL PATH...
  local label=$1 p; shift
  for p in "$@"; do mkdir -p "$at/pc${p%/*}"; [[ $p == */ || -e $at/pc$p ]] || echo x >"$at/pc$p"; setfattr -n security.selinux -v "system_u:object_r:$label:s0" "$at/pc$p"; done
}
two=/var/home/two
file unlabeled_t /etc/{passwd,shadow,group,gshadow} $two/ $two/.ssh/ $two/.ssh/authorized_keys $two/.local/ $two/.local/share/ $two/game/save /var/srv/new /var/lib/flatpak/app
file unlabeled_t "$two/a[1].txt" "$two/{x,y}"             # names that restorecon takes for patterns, and the files that these would name:
file samba_share_t $two/a1.txt $two/x
file samba_share_t /var/home/one/Shared/; file public_content_rw_t /var/srv/shared/
show() {
  local p
  for p in /etc/{passwd,shadow} /var/home/one/Shared $two{,/.ssh/authorized_keys,/.local/share,/game/save} "$two/a[1].txt" $two/a1.txt "$two/{x,y}" $two/x /var/srv/{new,shared} /var/lib/flatpak/app; do
    printf '  %-36s %s\n' "$p" "$(getfattr --only-values -n security.selinux "$at/pc$p" 2>/dev/null | cut -d: -f3)"
  done
}
labels() { echo "\$ tgos-labels $1"; chroot "$at/pc" env LD_PRELOAD=/usr/lib64/on.so /usr/libexec/tgos-labels "$1"; show; echo "  notes: $(ls "$at/pc/var/lib/tgos")"; }
echo "before"; show; labels start; labels rest
# The second note can't be written (a full disk): the first one stays, and the next start does both halves
file unlabeled_t $two/game/save; touch "$at/pc/var/lib/tgos/selinux-was-off"; mount -t tmpfs -o size=4k,nr_inodes=2 none "$at/pc/var/lib/tgos"; touch "$at/pc/var/lib/tgos/selinux-was-off"
echo "without room for the second note"; labels start; umount "$at/pc/var/lib/tgos"; echo "with room again"; labels start; labels rest
# Another version, with an /etc of its own, had SELinux off, and the start above was the first one with it. A Wi-Fi network was saved there
wifi=/etc/NetworkManager/system-connections/Home.nmconnection; file unlabeled_t $wifi; mkdir -p "$at/pc/etc/tgos"; touch "$at/pc/etc/tgos/selinux-was-off"
wifi() { printf '  %-36s %s\n' "${wifi##*/}" "$(getfattr --only-values -n security.selinux "$at/pc$wifi" 2>/dev/null | cut -d: -f3)"; }
echo "the first start of the version in which it was off, after another version's"; wifi; labels start | grep '^\$\|<\|notes'; wifi; echo "  notes in /etc/tgos: $(ls "$at/pc/etc/tgos")"
