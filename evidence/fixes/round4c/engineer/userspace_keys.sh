#!/bin/bash
# D4BP-6, step 1 driver: list the command-line keys the user space of localhost/tgos:dev2 (TGOS 0.1.1) reads. Read-only container without
# network; the initramfs is unpacked into its tmpfs. usage (tgos-lab, root): bash userspace_keys.sh > userspace_keys.txt
set -eu
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
echo "# command-line keys read by the user space of localhost/tgos:dev2 ($(podman image inspect --format '{{.Id}}' localhost/tgos:dev2 | cut -c1-12)); userspace_keys_in_image.py"
podman run --rm -i --pull=never --network=none --read-only --tmpfs /tmp:size=1500M -v "$HERE/userspace_keys_in_image.py:/mnt/keys.py:ro" localhost/tgos:dev2 bash -s <<'IN'
set -eu
echo "# $(rpm -q systemd dracut ostree bootc | tr '\n' ' ')"
mkdir /tmp/r; cd /tmp/r
/usr/lib/dracut/skipcpio /usr/lib/modules/*/initramfs.img | zstd -dc 2>/dev/null | cpio -idm --quiet --no-absolute-filenames \
  'usr/lib/dracut*' 'var/lib/dracut/*' 'usr/bin/*' 'usr/sbin/*' 'usr/lib/systemd/*' 'etc/*' 'usr/lib/udev/*' 'usr/lib/bootc/*' 'usr/lib/ostree/*' 'init' 2>/dev/null || true
cd /; python3 -I /mnt/keys.py /tmp/r
IN
