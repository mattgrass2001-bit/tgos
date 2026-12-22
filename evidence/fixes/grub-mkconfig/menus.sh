#!/usr/bin/bash
# Run as root in a chroot of the unpacked TGOS image: the boot menu that the image's own grub2-mkconfig makes, with the image's /etc/default/grub moved away and with it.
# Usage: menus.sh OUT_DIR. grub2-probe asks the disks of a real PC; a stand-in is bound over it here (in a mount namespace of its own) and answers with made-up values.
set -euo pipefail
[[ ${2:-} == inside ]] || exec unshare -m bash "$0" "$1" inside
out=$1; stub=$(mktemp -d); conf=/etc/default/grub
cat >"$stub/probe" <<'P'
#!/usr/bin/bash
t=""
while [[ $# -gt 0 ]]; do case $1 in --target=*) t=${1#--target=} ;; --target | -t) t=$2; shift ;; esac; shift; done
case $t in
  device) echo /dev/vda3 ;; fs) echo btrfs ;; fs_uuid) echo 11111111-2222-3333-4444-555555555555 ;; partuuid) echo aa ;;
  drive) echo '(hd0,gpt3)' ;; hints_string) echo '--hint=hd0,gpt3' ;; partmap) echo gpt ;;
esac
P
chmod 755 "$stub/probe"
mkdir -p /boot/grub2; [[ -e /boot/grub2/grubenv ]] || : >/boot/grub2/grubenv
mount --bind "$stub/probe" /usr/bin/grub2-probe
menu() { grub2-mkconfig 2>/dev/null; }
menu >"$out/menu-with-the-file.cfg"
mv "$conf" "$conf.away"; menu >"$out/menu-without-the-file.cfg"; mv "$conf.away" "$conf"
umount /usr/bin/grub2-probe; rm -r "$stub"
