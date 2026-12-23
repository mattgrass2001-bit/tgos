#!/usr/bin/bash
# The unit tgos-game-memory.service and the settings of Steam's units on the image's own systemd, without a PC: run.sh ROOT (an unpacked image, see tools/unpack-base.py). As root, on a throwaway machine.
# The files of this checkout are laid over ROOT with overlayfs; ROOT is not changed. The memory controller need not be there: what systemd is told is read, not what the kernel does.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd) repo=$(cd "$(dirname "$0")/../../../.." && pwd) t=$(mktemp -d /var/tmp/game-memory.XXXX)
mkdir "$t"/{up,work,root}; mount -t overlay overlay -o "lowerdir=$1,upperdir=$t/up,workdir=$t/work" "$t/root"
trap 'umount "$t/root"; rm -rf "$t"' EXIT
install -D -m 755 "$repo/image/files/usr/libexec/tgos/tgos-game-memory" "$t/root/usr/libexec/tgos/tgos-game-memory"
cp -r "$repo"/image/files/usr/lib/systemd/user/{tgos-game-memory.service,app-steam-.scope.d,plasma-kwin_wayland.service.d,plasma-plasmashell.service.d} "$t/root/usr/lib/systemd/user/"
cp -r "$repo"/image/files/usr/lib/systemd/user.conf.d "$t/root/usr/lib/systemd/"
bash "$repo/evidence/fixes/real-systemd/boot.sh" "$t/root" "$here/cases.sh"
