#!/bin/bash
# on-the-base.sh REPOSITORY UNPACKED-BASE (tools/unpack-base.py), as root in a mount namespace of its own (unshare -m): the build step, and the own sudo of the base, in a layer over it
set -eu; W=$1; d=$(mktemp -d /tmp/boot-windows.XXXX); trap 'umount $d/root/proc $d/root/dev $d/root 2>/dev/null; rm -rf $d' EXIT
mkdir $d/{up,work,root}; mount -t overlay overlay -o lowerdir="$2",upperdir=$d/up,workdir=$d/work $d/root; mount -t proc proc $d/root/proc; mount --bind /dev $d/root/dev
install -D -m 755 $W/image/files/usr/libexec/tgos/tgos-boot-windows-rule $d/root/usr/libexec/tgos/tgos-boot-windows-rule
python3 -I $W/image/build/boot-windows.py --root $d/root
r() { chroot $d/root "$@"; }
r sudo --version | head -1
r just --justfile /usr/share/ublue-os/just/86-bazzite-windows.just --show setup-boot-windows-steam | grep NOPASSWD
sed -n "s/^NARROW='\(.*\)'$/\1/p" $W/image/files/usr/libexec/tgos/tgos-boot-windows-rule | r visudo -cf -
r useradd -G wheel lab2; ls -l $d/root/usr/bin/sudo $d/root/etc/sudoers | cut -c1-40
echo "Defaults !pam_acct_mgmt, !pam_session, !pam_setcred" > $d/root/etc/sudoers.d/a-test   # a container has no accounts service
printf "#!/bin/sh\necho ran\n" > $d/root/usr/bin/efibootmgr
ask() { for a in "-n 0003" "" "-v" "-N" "-n 0003 -v" "-B -b 0003" "-o 0003"; do y=$(r setpriv --reuid=$(r id -u lab2) --regid=$(r id -g lab2) --init-groups sudo -n efibootmgr $a 2>&1 | tail -1); echo "  efibootmgr $a: $y"; done; }
echo "with the base's rule:"; echo '%wheel ALL=(root) NOPASSWD: /usr/sbin/efibootmgr' > $d/root/etc/sudoers.d/efibootmgr-config; ask
echo "after tgos-boot-windows-rule:"; r /usr/libexec/tgos/tgos-boot-windows-rule; stat -c '%a %U %n' $d/root/etc/sudoers.d/* | sed "s|$d/root||"; ask
