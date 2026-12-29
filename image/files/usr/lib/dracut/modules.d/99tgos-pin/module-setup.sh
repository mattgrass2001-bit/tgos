#!/bin/bash
# TGOS deployment pin (D-115; research/deployment-pinning.md). Added only when asked
# (dracut --add tgos-pin, image/build/build-initramfs.sh).
# - tgos-pin-config.service: on tgos.mode=protected boots whose composefs image has fs-verity (the files were migrated,
#   tgos-verity-migrate.service), /etc/ostree/prepare-root.conf asks ostree-prepare-root for composefs with fs-verity
#   (overlayfs verity=require on every file behind /usr). Other boots keep the base's config.
# - tgos-measure-deployment.service: measures the mounted deployment's composefs image into PCR 11 between systemd's
#   enter-initrd and leave-initrd barriers (systemd-pcrphase-initrd.service), on tgos.mode=protected boots.
# - tgos-cannot-measure (KI-535, D-460): what both of them run when a measurement failed, before the PC restarts: it chooses General
#   mode for the next start and says why on the screen. After a version whose last start was recorded it lets the PC try once more first,
#   and it leaves a version's starts to GRUB where GRUB goes back by itself to one that the chip could record.
# - tgos-tpm-wait.conf (KI-535): a start waits 10 s for a security chip that gives no answer, not 90.
# - tgos-read-settings (E-650): counts the local settings that differ from the ones the system came with, for a word that
#   tgos-measure-deployment measures before the deployment's.
# - tgos-pcrphase-initrd.conf: systemd's barrier runs on tgos.mode=protected boots only, measuring with
#   SYSTEMD_FORCE_MEASURE=1; systemd's measured-OS mode stays off, so systemd-tpm2-setup and the other measured-os units
#   never run (no persistent TPM objects or NV indexes on a TPM that Windows shares; review B1).
# - tgos-pcr-cap.conf, tgos-pcr-cap.sh: the emergency and rescue shells first extend PCR 11 with tgos-emergency, so no later
#   value is right; on a protected boot with a TPM 2.0 the shell does not start without it.
# - tgos-rawio-lock.service (D-129): on tgos.mode=protected boots, CAP_SYS_RAWIO leaves PID 1's bounding set before udev,
#   dracut's hooks and the boot splash start, as tgos-protected-hardening.service does in the real root; there an /etc
#   mask can stop it, here nothing in the real root can. tgos-measure-deployment measures the deployment as pinned only
#   where no process has the capability any more.
# - tgos-memory-guard.service (KI-385, D-345): on tgos.mode=protected boots, no program reaches the memory of another one that
#   it did not start, not even root's, and nobody can take that back before the next restart. tgos-measure-deployment tries it
#   and measures whether it holds. image/build/build-initramfs.sh builds the program for the image's own kernel.
# - tgos-initrd-smart.service (D-056, D-129): on tgos.mode=protected boots, reads the health of SATA disks just before the
#   lock, which no later process could do; tgos-disk-health in the real root judges the answers.
# - The initrd keeps the base's prepare-root.conf (enabled = yes); the image's own file asks for verity at deploy time, so
#   ostree writes every file's digest into the composefs image.
# - tgos-crash-reboot.conf: the initrd's systemd restarts instead of freezing when it crashes or cannot run the system's
#   init, so a counted start (D-135) falls back to the previous version (KI-151). Named to sort after the base's
#   system.conf.d files.
# - tgos-panic-restart.service (D-130): on every start, kernel.panic becomes 30 s where it was 0, so a kernel panic
#   (for example a system init that cannot be loaded) restarts the PC and the count goes on; the real root's
#   tgos-panic-restart-end puts the system's own setting back once greenboot's check has passed.
# - tgos-keep-blacklist.service (KI-553, D-472): on tgos.mode=protected boots, modprobe refuses the drivers of an earlier
#   module_blacklist=, of which the kernel keeps only the last: TGOS's own. `false` is what modprobe runs in their place.
# - tgos-nsswitch.conf (D-384): the initrd finds the groups of /usr/lib/group, which udev and systemd-tmpfiles ask for.

check() {
    # Say which program is missing: dracut logs require_binaries' reason only at debug level (first CI build of PR 130).
    local b missing=0
    for b in sha256sum readlink lsattr sleep systemctl smartctl find timeout mount umount false blockdev plymouth /usr/lib/systemd/systemd-pcrextend \
        /usr/libexec/tgos/tgos-memory-guard; do
        find_binary "$b" > /dev/null 2>&1 || { derror "tgos-pin: '$b' not found"; missing=1; }
    done
    [ "$missing" = 0 ] || return 1
    return 255
}

depends() {
    echo ostree systemd-pcrextend bash
    return 0
}

install() {
    inst_multiple sha256sum readlink lsattr sleep systemctl smartctl find timeout mount umount false blockdev plymouth /usr/libexec/tgos/tgos-memory-guard
    # smartctl's drive database, where the base has it (smartctl falls back to its built-in copy)
    [ -f /usr/share/smartmontools/drivedb.h ] && inst_simple /usr/share/smartmontools/drivedb.h
    inst_simple "$moddir/tgos-measure-deployment.sh" /usr/libexec/tgos-measure-deployment
    inst_simple "$moddir/tgos-cannot-measure.sh" /usr/libexec/tgos-cannot-measure
    inst_simple "$moddir/tgos-read-settings.sh" /usr/libexec/tgos-read-settings
    inst_simple "$moddir/tgos-pin-config.sh" /usr/libexec/tgos-pin-config
    inst_simple "$moddir/tgos-pcr-cap.sh" /usr/libexec/tgos-pcr-cap
    inst_simple "$moddir/tgos-rawio-lock.sh" /usr/libexec/tgos-rawio-lock
    inst_simple "$moddir/tgos-initrd-smart.sh" /usr/libexec/tgos-initrd-smart
    inst_simple "$moddir/tgos-panic-restart.sh" /usr/libexec/tgos-panic-restart
    inst_simple "$moddir/tgos-keep-blacklist.sh" /usr/libexec/tgos-keep-blacklist
    chmod 0755 "$initdir/usr/libexec/tgos-measure-deployment" "$initdir/usr/libexec/tgos-pin-config" \
        "$initdir/usr/libexec/tgos-pcr-cap" "$initdir/usr/libexec/tgos-rawio-lock" "$initdir/usr/libexec/tgos-initrd-smart" \
        "$initdir/usr/libexec/tgos-panic-restart" "$initdir/usr/libexec/tgos-read-settings" \
        "$initdir/usr/libexec/tgos-keep-blacklist" "$initdir/usr/libexec/tgos-cannot-measure"
    inst_simple "$moddir/tgos-measure-deployment.service" "$systemdsystemunitdir/tgos-measure-deployment.service"
    inst_simple "$moddir/tgos-pin-config.service" "$systemdsystemunitdir/tgos-pin-config.service"
    inst_simple "$moddir/tgos-rawio-lock.service" "$systemdsystemunitdir/tgos-rawio-lock.service"
    inst_simple "$moddir/tgos-memory-guard.service" "$systemdsystemunitdir/tgos-memory-guard.service"
    inst_simple "$moddir/tgos-initrd-smart.service" "$systemdsystemunitdir/tgos-initrd-smart.service"
    inst_simple "$moddir/tgos-panic-restart.service" "$systemdsystemunitdir/tgos-panic-restart.service"
    inst_simple "$moddir/tgos-keep-blacklist.service" "$systemdsystemunitdir/tgos-keep-blacklist.service"
    inst_simple "$moddir/tgos-pcrphase-initrd.conf" "$systemdsystemunitdir/systemd-pcrphase-initrd.service.d/tgos-protected.conf"
    inst_simple "$moddir/tgos-crash-reboot.conf" /usr/lib/systemd/system.conf.d/99-tgos-crash-reboot.conf
    inst_simple "$moddir/tgos-nsswitch.conf" /etc/nsswitch.conf
    local u
    for u in dev-tpm0 dev-tpmrm0; do
        inst_simple "$moddir/tgos-tpm-wait.conf" "$systemdsystemunitdir/$u.device.d/tgos-wait.conf"
    done
    for u in emergency rescue dracut-emergency; do
        inst_simple "$moddir/tgos-pcr-cap.conf" "$systemdsystemunitdir/$u.service.d/tgos-pcr-cap.conf"
    done
    # 98ostree copied the image's prepare-root.conf (verity); the initrd keeps the base's 'yes' for General boots.
    # `command`: inside this function a bare `install` is this function itself (third CI build of PR 130: endless
    # recursion, dracut's bash died with a segmentation fault).
    command install -D -m 0644 "$moddir/prepare-root-initrd.conf" "$initdir/usr/lib/ostree/prepare-root.conf"
    rm -f "$initdir/etc/ostree/prepare-root.conf"
    # Bazzite's network settings choose `bbr`, whose module is not in the initrd, so this one line can only fail there; the system reads the same file again and has the module (D-384).
    if [ -f "$initdir/usr/lib/sysctl.d/75-networking.conf" ]; then
        sed -i '/^net\.ipv4\.tcp_congestion_control=bbr$/d' "$initdir/usr/lib/sysctl.d/75-networking.conf"
    fi
    $SYSTEMCTL -q --root "$initdir" add-wants initrd-root-fs.target tgos-pin-config.service
    $SYSTEMCTL -q --root "$initdir" add-wants initrd.target tgos-measure-deployment.service
    $SYSTEMCTL -q --root "$initdir" add-wants sysinit.target tgos-rawio-lock.service
    $SYSTEMCTL -q --root "$initdir" add-wants sysinit.target tgos-memory-guard.service
    $SYSTEMCTL -q --root "$initdir" add-wants sysinit.target tgos-initrd-smart.service
    $SYSTEMCTL -q --root "$initdir" add-wants sysinit.target tgos-panic-restart.service
    $SYSTEMCTL -q --root "$initdir" add-wants sysinit.target tgos-keep-blacklist.service
}
