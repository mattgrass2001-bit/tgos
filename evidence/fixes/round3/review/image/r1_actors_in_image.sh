#!/usr/bin/bash
# r1 likelihood: who can change the protected entry's command line or mask a unit on the 0.1.1 image?
#   podman run --rm --pull=never --network=none -v <this dir>:/ev:ro localhost/tgos:dev2 bash /ev/r1_actors_in_image.sh
set -u
echo "== rpm-ostree polkit rule: actions granted WITHOUT authentication (kargs = org.projectatomic.rpmostree1.bootconfig)"
grep -o 'org\.projectatomic\.rpmostree1\.[a-z-]*' /usr/share/polkit-1/rules.d/org.projectatomic.rpmostree1.rules | sort -u
grep -c 'bootconfig' /usr/share/polkit-1/rules.d/org.projectatomic.rpmostree1.rules | sed 's/^/rules mentioning bootconfig: /'
grep -A3 '"org.projectatomic.rpmostree1.bootconfig"' /usr/share/polkit-1/actions/org.projectatomic.rpmostree1.policy | grep -E 'allow_(any|inactive|active)'
echo "== systemd unit management (systemctl mask) for non-root: org.freedesktop.systemd1.manage-unit-files defaults"
grep -A6 '"org.freedesktop.systemd1.manage-unit-files"' /usr/share/polkit-1/actions/org.freedesktop.systemd1.policy | grep -E 'allow_(any|inactive|active)'
echo "== GRUB menu editing: superuser/password only if a user.cfg exists (none shipped in the image)"
cat /usr/lib/bootupd/grub2-static/configs.d/01_users.cfg
find / -xdev -name user.cfg -path '*grub*' 2>/dev/null | head -3; echo "(end of user.cfg search)"
