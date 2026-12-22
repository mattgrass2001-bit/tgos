#!/bin/bash
# After a hibernation, the kernel that continues still holds /boot's files as they were, while GRUB has written a lower count into grubenv.
# Shows on a file system in a file (ext4, as /boot is) that a read then gives the old count, and that tgos-failed-updates' read_afresh()
# gives the one on the disk. UNIT: no PC hibernates here; a write below the mounted file system stands in for GRUB's.
#   sudo hibernation_cache.sh [PROGRAM]      (needs a loop device)
set -euo pipefail
prog=$(realpath "${1:-$(dirname "$0")/../../../image/files/usr/libexec/tgos/tgos-failed-updates}")
d=$(mktemp -d); truncate -s 64M "$d/img"; mkfs.ext4 -q "$d/img"; mkdir "$d/boot"
loop=$(losetup -f --show "$d/img"); mount "$loop" "$d/boot"
trap 'umount "$d/boot"; losetup -d "$loop"' EXIT
python3 -I - "$loop" "$d/boot/grubenv" "$prog" <<'PY'
import importlib.machinery, importlib.util, mmap, os, subprocess, sys
from pathlib import Path
loop, env, prog = sys.argv[1:]
def seen(): return Path(env).read_bytes()[25:39].decode()
Path(env).write_bytes(b"# GRUB Environment Block\nboot_counter=4\n".ljust(1024, b"#")); os.sync()
print("before the hibernation:               ", seen())
block = int(subprocess.run(["filefrag", "-v", "-b4096", env], capture_output=True, text=True, check=True).stdout.splitlines()[3].split()[3].rstrip("."))
fd, page = os.open(loop, os.O_RDWR | os.O_DIRECT), mmap.mmap(-1, 4096)
os.preadv(fd, [page], block * 4096); assert page[:6] == b"# GRUB"
page[:] = page[:].replace(b"boot_counter=4", b"boot_counter=3"); os.pwritev(fd, [page], block * 4096); os.close(fd)
print("GRUB wrote 3 to the disk; a read says:", seen())
loader = importlib.machinery.SourceFileLoader("fu", prog); fu = importlib.util.module_from_spec(importlib.util.spec_from_loader("fu", loader)); loader.exec_module(fu)
fu.read_afresh(Path(env))
print("after read_afresh():                  ", seen())
PY
