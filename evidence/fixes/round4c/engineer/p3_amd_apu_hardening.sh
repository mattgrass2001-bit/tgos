#!/bin/bash
# The image's UNMODIFIED tgos-protected-hardening on a modelled protected boot of an AMD APU, once with every IOMMU group
# translated (Linux <= 7.3 with amd_iommu=force_isolation) and once with the integrated GPU's group in an identity domain,
# which is where Linux >= 7.4 always puts it (commit bf5bdfd1f8d4 quirks_force_identity_mapping(), "whatever
# amd_iommu=force_isolation says": src/tgos/policy/checks.py amd_apu_igpu_identity_groups()).
# Isolation: private mount and PID namespaces, tmpfs over /run and /sys/kernel, /proc/sys read-only, CAP_SYS_RAWIO already out
# of the bounding set (so the script does not re-execute anything), and a stub `systemctl` that only does what
# tgos-protected-selftest.service does (runs the script's own --selftest). The lab's systemd is never contacted.
# Usage: p3_amd_apu_hardening.sh <outdir>
set -u
HERE=$(cd "$(dirname "$0")" && pwd); SCRIPT=${SCRIPT:-/srv/tgos-lab/repo/image/files/usr/libexec/tgos/tgos-protected-hardening}
OUT=${1:?outdir}; mkdir -p "$OUT"
if [ "${2:-}" != inner ]; then
  for CASE in translated igpu-identity; do
    unshare --mount --pid --fork --mount-proc setpriv --bounding-set=-sys_rawio --inh-caps=-sys_rawio bash "$0" "$OUT" inner "$CASE"
  done
  exit 0
fi
CASE=$3
W=$(mktemp -d); mount -t tmpfs tmpfs "$W"; mkdir -p "$W/bin"
printf '%s\n' "$(sed -n 2p /srv/tgos-lab/repo/tests/vectors/tgos-dev-protected/runtime.txt)" >"$W/cmdline"
cat >"$W/bin/systemctl" <<EOF
#!/bin/bash
case "\$*" in "start tgos-protected-selftest.service") exec bash $SCRIPT --selftest ;; *) echo "stub systemctl \$*" >&2; exit 0 ;; esac
EOF
chmod +x "$W/bin/systemctl"
mount --bind "$W/cmdline" /proc/cmdline
mount --bind /proc/sys /proc/sys && mount -o remount,ro,bind /proc/sys
mount -t tmpfs tmpfs /run; mount -t tmpfs tmpfs /sys/kernel
umh=$W/bset; echo "4294836223	511" >"$umh"; mount --bind "$umh" /proc/sys/kernel/usermodehelper/bset 2>/dev/null
i=0
for dev in 0000:00:01.0 0000:00:02.0 0000:00:08.1 0000:01:00.0 0000:c4:00.0 0000:c4:00.1; do   # c4:00.0: 1002:15bf VGA, amdgpu
  g=/sys/kernel/iommu_groups/$i; mkdir -p "$g/devices/$dev"
  [ "$CASE" = igpu-identity ] && [ "$dev" = 0000:c4:00.0 ] && echo identity >"$g/type" || echo DMA >"$g/type"
  i=$((i + 1))
done
echo "== $CASE: group types: $(cat /sys/kernel/iommu_groups/*/type | tr '\n' ' ')"
PATH=$W/bin:$PATH bash "$SCRIPT"; rc=$?
echo "   exit status $rc (tgos-protected-hardening.service is Type=oneshot: $([ $rc = 0 ] && echo active || echo FAILED))"
cp /run/tgos/protected-hardening.json "$OUT/p3_hardening-$CASE.json"
python3 - "$OUT/p3_hardening-$CASE.json" <<'PY'
import json, sys
d = json.load(open(sys.argv[1]))
print("   result:", d["result"], "| problems:", d["problems"], "| identity_groups:", d["identity_groups"], "| lock active:", d["iommu_type_lock"]["active"])
PY
