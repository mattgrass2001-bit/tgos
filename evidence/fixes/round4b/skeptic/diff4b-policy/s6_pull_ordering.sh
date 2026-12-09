#!/bin/bash
# Skeptic D4BP-6: what the TGOS 0.1.1 image would do with systemd.pull= (read-only container, no network, nothing is started or downloaded).
#  1. the initramfs: is there a reader of rd.systemd.pull= at all?
#  (the generated units are placed in /run/systemd/system: systemd-analyze uses a temporary generator directory of its own)
#  2. the units the image's own systemd-import-generator writes, checked by the image's own systemd-analyze together with the image's boot
#     transaction: does http:// (After=network-online.target) fit before systemd-sysext.service (Before=sysinit.target)?
IMG=localhost/tgos:dev2
echo "== 1. initramfs of the image: files that read systemd.pull= (systemd-import-generator), import or sysext tools"
podman run --rm --pull=never --network=none $IMG bash -c 'lsinitrd /usr/lib/modules/*/initramfs.img 2>/dev/null | grep -cE "systemd-import|systemd-pull|systemd-sysext|importd"'
gen() {   # $1 = word
  podman run --rm --pull=never --network=none --read-only --tmpfs /tmp --tmpfs /run -e SYSTEMD_LOG_TARGET=console \
    -e SYSTEMD_PROC_CMDLINE="$(sed -n 2p /srv/tgos-lab/repo/tests/vectors/tgos-dev-protected/runtime.txt) $1" $IMG bash -c '
    mkdir -p /run/systemd/system /tmp/e /tmp/l
    /usr/lib/systemd/system-generators/systemd-import-generator /run/systemd/system /tmp/e /tmp/l >/dev/null 2>&1; echo "   generator exit status $?"
    for f in /run/systemd/system/systemd-import*.service; do grep -hE "^(After|Before|Wants)=" "$f" | sed "s/^/      /"; done
    unset SYSTEMD_PROC_CMDLINE
    systemd-analyze verify --man=no graphical.target >/tmp/verify.txt 2>&1; echo "   systemd-analyze verify exit status $?, $(wc -l </tmp/verify.txt) lines"; grep -iE "cycle|deleted" /tmp/verify.txt | sort -u | head -40'
}
echo "== 0. control: the same check without any import unit"
gen quiet
echo "== 2a. systemd.pull=tar,sysext,verify=no,runtime=yes:x:http://192.0.2.1/x.tar"
gen 'systemd.pull=tar,sysext,verify=no,runtime=yes:x:http://192.0.2.1/x.tar'
echo "== 2b. systemd.pull=tar,confext,verify=no:y:http://192.0.2.1/y.tar"
gen 'systemd.pull=tar,confext,verify=no:y:http://192.0.2.1/y.tar'
echo "== 2c. systemd.pull=tar,sysext,verify=no:y:file:///var/tmp/y.tar (the file must already be on this machine's disk)"
gen 'systemd.pull=tar,sysext,verify=no:y:file:///var/tmp/y.tar'
