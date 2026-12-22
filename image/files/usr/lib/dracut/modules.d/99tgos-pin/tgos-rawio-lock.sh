#!/bin/bash
# TGOS (D-129): on Protected Gaming Mode starts, CAP_SYS_RAWIO leaves PID 1's capability bounding set in the initrd.
#
# Without CAP_SYS_RAWIO nobody can give an IOMMU group an identity (passthrough) domain at runtime, which would let a
# device without a driver read and write memory past the IOMMU (threat model R2; tgos-protected-hardening.service does the
# same drop after the switch to the real root). There, a mask in the real root's /etc stops that unit, and no measurement
# shows it. Here, the drop is made by TGOS's own initramfs, which K-10 identifies by its PCR 9 digest, and the real root's
# configuration cannot undo it: a capability that left the bounding set comes back only with a new boot, and PID 1 keeps
# its bounding set through the switch to the real root (execve). tgos-measure-deployment then measures the deployment as
# pinned only if PID 1, the kernel's usermode helpers and every process still running lack CAP_SYS_RAWIO, so K-11 shows
# the lock.
#
# Mechanism, as in the real root: a CapabilityBoundingSet= drop-in in /run (this boot only) and `systemctl
# daemon-reexec`; the new PID 1 drops the capability from its own bounding set and from the usermode helpers' while it
# starts up (systemd v262 src/core/main.c initialize_runtime). The unit runs before udev, the boot splash and dracut's
# hooks, so none of them is started with the capability. A failure here does not stop the start: the real root's unit
# tries again, and K-11 shows the deployment as unpinned.
set -u
DROPIN_DIR=/run/systemd/system.conf.d
DROPIN=$DROPIN_DIR/40-tgos-initrd-rawio.conf
PID1_STATUS=/proc/1/status
CAP_SYS_RAWIO=17

capbnd() {                                       # read in one go: line by line, the lines can tear (E-370)
    local status key value
    { status=$(< "$1"); } 2> /dev/null || return 1
    while read -r key value; do
        [ "$key" = CapBnd: ] && { echo "$value"; return 0; }
    done <<< "$status"
    return 1
}
has_rawio() {
    case "$1" in
        ""|*[!0-9a-fA-F]*) return 0 ;;          # unreadable: treated as still there
    esac
    (( (16#$1 >> CAP_SYS_RAWIO) & 1 ))
}

before=$(capbnd "$PID1_STATUS") || before=""
if ! has_rawio "$before"; then
    echo "tgos-rawio-lock: PID 1 has no CAP_SYS_RAWIO in its bounding set already (CapBnd $before)"
    exit 0
fi
mkdir -p "$DROPIN_DIR" &&
    printf '%s\n' "# Written by tgos-rawio-lock.service in the initrd on a Protected Gaming Mode start (/run: this boot only; D-129)." \
        "[Manager]" "CapabilityBoundingSet=~CAP_SYS_RAWIO" > "$DROPIN.tmp" &&
    mv -f "$DROPIN.tmp" "$DROPIN" || { echo "tgos-rawio-lock: cannot write $DROPIN"; exit 1; }
if ! systemctl daemon-reexec; then
    echo "tgos-rawio-lock: systemctl daemon-reexec failed"
    exit 1
fi
# systemctl returns once the old instance has gone; the new one drops the capability while it starts up, before it answers
# on its private socket again (as in tgos-protected-hardening).
for (( i = 0; i < 300; i++ )); do                 # 30 s at most; no seq in the initrd
    systemctl show -p Version --value > /dev/null 2>&1 && break
    sleep 0.1
done
after=$(capbnd "$PID1_STATUS") || after=""
if has_rawio "$after"; then
    echo "tgos-rawio-lock: PID 1 still has CAP_SYS_RAWIO in its bounding set (CapBnd ${after:-unreadable})"
    exit 1
fi
echo "tgos-rawio-lock: CAP_SYS_RAWIO left PID 1's bounding set (CapBnd $before -> $after)"
exit 0
