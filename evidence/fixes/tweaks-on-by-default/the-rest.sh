#!/bin/bash
# Runs in the base, started by on-the-base.sh as root. $1: base (as Bazzite has it) or tgos.
bad=0
is() { if [ "$2" = "$3" ]; then echo "  ok   $1: $2"; else echo "  BAD  $1: $2, expected $3"; bad=1; fi; }
who=$1; tgos() { [ "$who" = tgos ] && echo "$1" || echo "$2"; }

echo "== $1: the password in a terminal"
visudo -cf /etc/sudoers; ls -l /etc/sudoers.d | tail -n +2
typed() { python3 -I /tweaks/type-a-password.py only-for-this-test; }
is "sudo asks, and somebody types 18 characters" "$(typed)" "$(tgos '****************** and it is accepted' 'nothing shown and it is accepted')"
mkdir /tmp/as-root; printf '#!/bin/bash\nexec "$@"\n' >/tmp/as-root/sudo; chmod 755 /tmp/as-root/sudo      # the switch runs as root here already
ujust() { PATH=/tmp/as-root:$PATH just --justfile /usr/share/ublue-os/just/"$1" "${@:2}"; }
[ "$1" = base ] || cp -p /etc/sudoers.d/enable-pwfeedback /tmp/ours
ujust 80-bazzite.just password-feedback on | tail -n 1; is "turned on with Bazzite's switch" "$(typed)" "****************** and it is accepted"
[ "$1" = base ] || is "TGOS's file and the one that the switch writes (mode, owner, size, text)" "$(cd /tmp; stat -c '%a %U %G %s' ours; cat ours)" "$(cd /etc/sudoers.d; stat -c '%a %U %G %s' enable-pwfeedback; cat enable-pwfeedback)"
slip() { python3 -I /tweaks/type-a-password.py "$1" | sed 's/^.* and it/it/'; }                          # the backspace key sends 0x7f, Ctrl+U 0x15, Ctrl+W 0x17
is "a wrong ö, one Backspace, the rest" "$(slip $'only-ö\x7ffor-this-test')" "it is refused"; is "a wrong ö, two Backspaces, the rest" "$(slip $'only-ö\x7f\x7ffor-this-test')" "it is accepted"
is "a wrong x, one Backspace, the rest" "$(slip $'only-x\x7ffor-this-test')" "it is accepted"; is "a wrong word, Ctrl+U, the password" "$(slip $'wrong\x15only-for-this-test')" "it is accepted"
is "a wrong word, Ctrl+W, the password" "$(slip $'wrong\x17only-for-this-test')" "it is refused"
ujust 80-bazzite.just password-feedback off; is "turned off with it" "$(typed)" "nothing shown and it is accepted"; is "its file" "$(ls /etc/sudoers.d)" ""

echo "== $1: the driver that udev loads for a device"
kernel=$(ls /usr/lib/modules); export SYSTEMD_DEVICE_VERIFY_SYSFS=0                                 # /sys is made up: udev shall read it all the same
device() {                                                 # NAME SUBSYSTEM MODALIAS [ATTRIBUTE=VALUE...]: makes it, and says which rules of TGOS did something: the program they start, or the value they write
  local d=/sys/devices/made-up/$1 a; shift
  rm -rf /sys/devices/made-up; mkdir -p "$d" "/sys/bus/$1/devices"; ln -s "/sys/bus/$1" "$d/subsystem"; echo "$2" >"$d/modalias"; echo "MODALIAS=$2" >"$d/uevent"
  for a in "${@:3}"; do mkdir -p "$(dirname "$d/${a%%=*}")"; echo "${a#*=}" >"$d/${a%%=*}"; done
  python3 -I /tweaks/answer-the-questions.py
  udevadm test --action=add "$d" >/tmp/said 2>&1 || { cat /tmp/said; exit 1; }
}
drivers() {                                                # the same: which drivers it gets. By itself: what udev does for every device, `kmod load $env{MODALIAS}`, which obeys the lists of drivers that are kept from loading (-b). Without the modules that a driver needs
  local by; device "$@"
  by=$(comm -12 <(modprobe -R -S "$kernel" "$3" 2>/dev/null | sort -u) <(modprobe -b -n -v -S "$kernel" "$3" 2>/dev/null | sed -nE 's|^insmod .*/([^/ ]+)\.ko.*|\1|p' | tr - _ | sort -u) | tr '\n' ' ')
  by+=$(sed -nE "s|^.*(/usr/sbin/modprobe [a-z0-9_ -]+).*|\1|p" /tmp/said | sort -u | while read -r p a; do [[ $a = -a* ]] || a="-a $a"; $p -R -S "$kernel" $a; done | sed 's/$/ (by a rule of TGOS)/' | tr '\n' ' ')
  by=${by% }; echo "${by:-none}"
}
new() { [ "$who" = tgos ] && echo "$(for d; do printf '%s (by a rule of TGOS) ' "$d"; done | sed 's/ $//')" || echo none; }
pci() { local v=$1 c=$2 d=$3; drivers 0000:04:00.0 pci "pci:v0000${v^^}d0000${d}sv00001028sd00000019bc${c:0:2}sc${c:2:2}i00" vendor="0x$v" class="0x${c}00"; }
usb() { drivers 1-4 usb "usb:v${1^^}p${2^^}d0100dc00dsc00dp00icFFiscFFipFFin00" idVendor="$1" idProduct="$2"; }

is "Wi-Fi card BCM4350 (Dell XPS 13 of 2015)" "$(pci 14e4 0280 43A3)" "$(new brcmfmac)"
is "Wi-Fi card BCM43602 (MacBook Pro of 2015)" "$(pci 14e4 0280 43BA)" "$(new brcmfmac)"
is "network card BCM5762, for a cable" "$(pci 14e4 0200 1687)" tg3
is "Wi-Fi card by Intel" "$(pci 8086 0280 2725)" iwlwifi
cp -p /etc/modprobe.d/default-disable-broadcom-wl.conf /tmp/of-the-base
ujust 50-akmods.just configure-broadcom-wl enable; is "BCM4350 after \`ujust configure-broadcom-wl enable\`" "$(pci 14e4 0280 43A3)" wl
ujust 50-akmods.just configure-broadcom-wl disable; is "BCM4350 after \`ujust configure-broadcom-wl disable\`" "$(pci 14e4 0280 43A3)" "brcmfmac$([ "$who" = base ] || echo ' brcmfmac (by a rule of TGOS)')"
rm /etc/modprobe.d/broadcom-wl-blacklist.conf; cp -p /tmp/of-the-base /etc/modprobe.d/default-disable-broadcom-wl.conf
own() { echo "$1" >/etc/modprobe.d/mine.conf; is "$2 with the line \"$1\" in a file of one's own" "$("${@:3}")" none; rm /etc/modprobe.d/mine.conf; }
own "blacklist brcmfmac" BCM4350 pci 14e4 0280 43A3; own "blacklist mt76x2u" MT7612U usb 0e8d 7612

is "USB Wi-Fi adapter with MT7612U" "$(usb 0e8d 7612)" "$(new xone_dongle mt76x2u)"
is "USB Wi-Fi adapter ASUS USB-AC55" "$(usb 0b05 17eb)" "$(new xone_dongle mt76x2u)"
is "USB Wi-Fi adapter with MT7610U, which another driver knows" "$(usb 0e8d 7610)" mt76x0u
is "Xbox dongle" "$(usb 045e 02e6)" xone_dongle
all=$(sed -nE 's/^alias usb:v(....)p(....)d\*.* mt76x2u$/\1:\2/p' "/usr/lib/modules/$kernel/modules.alias" | while IFS=: read -r v p; do [ "$(grep -c "usb:v${v}p${p}d" "/usr/lib/modules/$kernel/modules.alias")" != 1 ] || echo "$v:$p"; done | sort | tr '\n' ' ')
echo "  the adapters that only mt76x2u knows: $all"
missed=""; for i in $all; do [ "$(usb "$(tr A-F a-f <<<"${i%:*}")" "$(tr A-F a-f <<<"${i#*:}")")" = "$(new xone_dongle mt76x2u)" ] || missed+="$i "; done; is "each of them as above; others" "$missed" ""

echo "== $1: the driver for older Logitech wheels, which the initramfs loads at each start"
knows() { sed -nE "s/^alias hid:b0003g\\*v0000046Dp0000(....) $1\$/\1/p" "/usr/lib/modules/$kernel/modules.alias" | sort; }
echo "  the devices that the kernel's hid_logitech knows: $(knows hid_logitech | tr '\n' ' ')"
is "those of them that hid_logitech_new does not know" "$(comm -23 <(knows hid_logitech) <(knows hid_logitech_new))" ""
if [ "$who" = base ]; then
  lsinitrd "/usr/lib/modules/$kernel/initramfs.img" 2>/dev/null | sed -nE 's|^.* ([^ ]*/)?([^/ ]+/[^/ ]+)$|\2|p' >/tmp/initramfs
  is "in the initramfs: the driver, and the list that loads it" "$(grep -xE 'new-lg4ff/hid-logitech-new.ko.xz|modules-load.d/new-lg4ff.conf' /tmp/initramfs | sort | tr '\n' ' ')" "modules-load.d/new-lg4ff.conf new-lg4ff/hid-logitech-new.ko.xz "
  is "in the initramfs: the list of /etc that would keep it from loading" "$(grep hid-logitech-dd.conf /tmp/initramfs)" ""
fi

echo "== $1: the port above an NVMe disk"
mkdir -p /sys/class/dmi /sys/devices/virtual/dmi/id; ln -sfn /sys/devices/virtual/dmi/id /sys/class/dmi/id; ln -sfn /sys/class/dmi /sys/devices/virtual/dmi/id/subsystem; echo >/sys/devices/virtual/dmi/id/uevent
port() {                                                   # BOARD MAKER CLASS WAKES: what udev writes into the switch of the port
  echo "$1" >/sys/devices/virtual/dmi/id/board_name; echo "$2" >/sys/devices/virtual/dmi/id/board_vendor
  device 0000:00:01.1/0000:01:00.0 pci "pci:v0000144Dd0000A808sv00sd00bc${3:0:2}sc${3:2:2}i02" class="0x${3}02" ../power/wakeup="$4"
  sed -n 's|^.*skipping writing "\([a-z]*\)" to sysfs attribute "../power/wakeup".*$|power/wakeup becomes \1|p' /tmp/said
}
unit() { mkdir -p /etc/systemd/system; printf '[Service]\nType=oneshot\nExecStart=%s\n[Install]\nWantedBy=multi-user.target\n' "$1" >/etc/systemd/system/mine.service; }
G="Gigabyte Technology Co., Ltd."
for b in "B550 AORUS ELITE V2" "A520M K V2"; do is "$b" "$(port "$b" "$G" 0108 enabled)" "$(tgos 'power/wakeup becomes disabled' '')"; done
is "B650 AORUS ELITE AX" "$(port "B650 AORUS ELITE AX" "$G" 0108 enabled)" ""
is "a board of another maker" "$(port "ROG STRIX B550-F GAMING" "ASUSTeK COMPUTER INC." 0108 enabled)" ""
is "a network card behind the port" "$(port "B550 AORUS ELITE V2" "$G" 0200 enabled)" ""
unit "/bin/sh -c 'echo GPP0 > /proc/acpi/wakeup'"; is "B550 AORUS ELITE V2 with the unit from the Arch wiki, which turns the switch around at each start" "$(port "B550 AORUS ELITE V2" "$G" 0108 enabled)" ""; rm /etc/systemd/system/mine.service
unit "/usr/local/bin/no-wake.sh"; is "B550 AORUS ELITE V2 with a unit that starts a script /usr/local/bin/no-wake.sh, which can't be read yet" "$(port "B550 AORUS ELITE V2" "$G" 0108 enabled)" ""; rm /etc/systemd/system/mine.service
is "a port that may not wake the PC already" "$(port "B550 AORUS ELITE V2" "$G" 0108 disabled)" ""
exit $bad
