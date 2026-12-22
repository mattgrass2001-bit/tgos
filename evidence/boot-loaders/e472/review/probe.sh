set -e
S=/tmp/wt-472/image/files/usr/libexec/tgos/tgos-boot-loader-update
B=/tmp/scratch472/p/bin; rm -rf /tmp/scratch472/p; mkdir -p $B
printf '#!/bin/bash\nif [[ "$*" == "update --help" ]]; then echo --skip-ms-2023-cert-check; exit 0; fi\necho "bootupctl $*"\n' > $B/bootupctl
printf '#!/bin/bash\nexit 0\n' > $B/mountpoint; chmod +x $B/*
N=/tmp/scratch472/p/new; E=/tmp/scratch472/p/esp
for f in shim/1/EFI/BOOT/BOOTX64.EFI shim/1/EFI/fedora/shimx64.efi grub2/1/EFI/fedora/grubx64.efi; do mkdir -p $N/$(dirname $f); echo "$f" > $N/$f; r=EFI/${f#*/*/EFI/}; mkdir -p $E/$(dirname $r); cp $N/$f $E/$r; done
echo new > $N/grub2/1/EFI/fedora/grubx64.efi
# a tracked shim in a folder the update does not bring (bootupd's state-based removal)
mkdir -p $E/EFI/centos; echo old > $E/EFI/centos/shimx64.efi
PATH=$B:$PATH bash $S $E $N
