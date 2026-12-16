#!/bin/sh
# TGOS (D-115, PROTOTYPE): on Protected Gaming Mode boots ostree-prepare-root mounts composefs with fs-verity required.
# prepare-root reads /usr/lib/ostree/prepare-root.conf, then /etc/ostree/prepare-root.conf; the last file found replaces
# the whole configuration, so this file must carry every setting.
set -eu
mkdir -p /etc/ostree
cat > /etc/ostree/prepare-root.conf.tmp <<'CONF'
[composefs]
enabled = verity
[sysroot]
readonly = true
CONF
mv /etc/ostree/prepare-root.conf.tmp /etc/ostree/prepare-root.conf
echo "tgos-pin-config: composefs with fs-verity required on this boot"
