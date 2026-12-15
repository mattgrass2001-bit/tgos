#!/usr/bin/env bash
# Which words of the kernel command line do the programs of the trial image read? evidence/fixes/round4c/engineer/userspace_keys.sh with another image, compared with the list that the
# kernel section wrote for 0.1.8 from the base (tests/fixtures/kernel/userspace-keys-tgos-0.1.8.tsv): cmdline-words.sh REPO IMAGE
set -euo pipefail
REPO=${1:?}; IMAGE=${2:?}; T=$(mktemp -d /var/tmp/cmdline-words.XXXXXX)
{
podman run --rm -i --pull=never --network=none --read-only --tmpfs /tmp:size=1500M -v "$REPO/evidence/fixes/round4c/engineer/userspace_keys_in_image.py:/mnt/keys.py:ro" "$IMAGE" bash -s <<'IN'
set -eu
echo "# $(rpm -q systemd dracut ostree bootc | tr '\n' ' ')"
mkdir /tmp/r; cd /tmp/r
/usr/lib/dracut/skipcpio /usr/lib/modules/*/initramfs.img | zstd -dc 2>/dev/null | cpio -idm --quiet --no-absolute-filenames \
  'usr/lib/dracut*' 'var/lib/dracut/*' 'usr/bin/*' 'usr/sbin/*' 'usr/lib/systemd/*' 'etc/*' 'usr/lib/udev/*' 'usr/lib/bootc/*' 'usr/lib/ostree/*' 'init' 2>/dev/null || true
cd /; python3 -I /mnt/keys.py /tmp/r
IN
} 2>&1 | grep -v "INFO Not using native diff" >"$T/image.tsv"
echo "# $(date -u +%Y-%m-%dT%H:%M:%SZ) VIRTUAL: the words that the programs of $IMAGE ($(podman image inspect --format '{{.Id}}' "$IMAGE" 2>/dev/null | cut -c1-12)) read from the kernel command line"
head -1 "$T/image.tsv"
grep -v '^#' "$T/image.tsv" | cut -f1 | sort -u >"$T/a"; grep -v '^#' "$REPO/tests/fixtures/kernel/userspace-keys-tgos-0.1.8.tsv" | cut -f1 | sort -u >"$T/b"
echo "in the image: $(wc -l <"$T/a") words; in the list of the kernel section: $(wc -l <"$T/b")"
echo "only in the image: $(comm -23 "$T/a" "$T/b" | tr '\n' ' ')"
echo "only in the list: $(comm -13 "$T/a" "$T/b" | tr '\n' ' ')"
echo "$T"
