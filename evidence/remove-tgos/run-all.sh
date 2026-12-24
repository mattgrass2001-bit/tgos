#!/bin/sh
# All runs, one after the other, each from a fresh copy of its disk. Needs: sh build.sh first.
# Ubuntu packages: qemu-system-x86 ovmf swtpm mtools gdisk dosfstools e2fsprogs openssl sbsigntool gnu-efi gcc
# Python venv in ./venv with: virt-firmware pyte
set -u
T="./venv/bin/python3 drive.py"
SB="--sb --tpm"
$T control-before-deletion before tgos-first $SB 'expect:TGOS-BOOT-PARTITION-FOUND@200' 'snap:menu'
$T a-partitions-deleted deleted tgos-first $SB 'expect:grub>@200' 'snap:at-once' 'wait:120' 'snap:after-120s' \
    'type:ls' 'wait:5' 'type:echo $prefix $boot $BOOT_UUID' 'wait:5' 'snap:ls'
$T b-exit deleted tgos-first $SB 'expect:grub>@200' 'type:exit' 'expect:STAND-IN-END@90' 'wait:30' 'snap:after-exit'
$T b2-exit-no-windows-entry deleted tgos-only $SB 'expect:grub>@200' 'type:exit' 'wait:60' 'snap:after-exit'
$T b-fwsetup deleted tgos-first $SB 'expect:grub>@200' 'type:fwsetup' 'expect:Boot Manager@90' 'wait:5' 'snap:firmware-setup' \
    'key:down' 'key:down' 'key:enter' 'wait:5' 'snap:boot-manager-list' 'key:down' 'key:enter' 'expect:STAND-IN-END@90' 'snap:windows-chosen'
$T c-windows-first deleted windows-first $SB 'expect:STAND-IN-END@200' 'wait:5' 'snap:start'
$T d1-fedora-folder-deleted nofedora tgos-first $SB 'expect:STAND-IN-END@200' 'wait:20' 'snap:start'
$T d2-no-windows-entry nofedora tgos-only $SB 'wait:60' 'snap:after-60s' 'wait:90' 'snap:after-150s'
$T d2-key-pressed nofedora tgos-only $SB 'expect:Press any key to stop system reset@120' 'snap:countdown' 'key:down' 'wait:3' \
    'snap:menu' 'key:down' 'key:enter' 'expect:Press any key to stop system reset@90' 'snap:after-continue-boot'
$T d3-no-entries-at-all nofedora none $SB 'wait:80' 'snap:after-80s'
$T d4-only-bootx64-shim nofedora-nofb tgos-only $SB 'wait:60' 'snap:after-60s' 'wait:60' 'snap:after-120s'
$T d5-only-bootx64-shim-no-entries nofedora-nofb none $SB 'wait:90' 'snap:after-90s'
$T d6-bootx64-restored restored tgos-only $SB 'expect:STAND-IN-END@200' 'wait:5' 'snap:start'
$T e-no-entries-fedora-folder-left deleted none $SB 'expect:grub>@250' 'wait:10' 'snap:start'
# as in the first finding: Secure Boot off, no TPM
$T sboff-a-and-exit deleted tgos-first 'expect:grub>@200' 'snap:prompt' 'type:exit' 'expect:STAND-IN-END@90' 'snap:after-exit'
$T sboff-d2-no-windows-entry nofedora tgos-only 'wait:90' 'snap:after-90s'
