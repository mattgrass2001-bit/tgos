#!/bin/bash
# Runs in the base, started by on-the-base.sh as the account "gamer". $1: base (as Bazzite has it) or tgos (after the build step).
bad=0; file=~/.config/environment.d/99-proton-fsr4.conf
card() {                                                   # vendor class device: the only graphics card of the PC, beside a USB controller
  rm -rf /sys/bus/pci/devices/*
  mkdir /sys/bus/pci/devices/0000:00:14.0 /sys/bus/pci/devices/0000:03:00.0
  (cd /sys/bus/pci/devices/0000:00:14.0; echo 0x8086 >vendor; echo 0x0c0330 >class; echo 0x7a60 >device)
  (cd /sys/bus/pci/devices/0000:03:00.0; echo "$1" >vendor; echo "$2" >class; echo "$3" >device)
}
session() {                                                # the value after a sign-in: the generators run as `man systemd.environment-generator` says, each with what those before it said
  local g line value=
  for g in /usr/lib/systemd/user-environment-generators/*; do
    while IFS= read -r line; do case $line in PROTON_FSR4_UPGRADE=*) value=${line#*=} ;; esac; done < <(PROTON_FSR4_UPGRADE=$value "$g" 2>/dev/null)
  done
  echo "${value:-not set}"
}
is() { if [ "$2" = "$3" ]; then echo "  ok   $1: $2"; else echo "  BAD  $1: $2, expected $3"; bad=1; fi; }
fresh() { rm -rf ~; mkdir -p ~; cd ~ || exit 1; }
portal() { ujust global-fsr4 status portal; }
echo "== $1"
if [ "$1" = base ]; then on="not set" shown=disable; else on=1 shown=enable-manifest; fi
fresh; card 0x1002 0x030000 0x7550
is "RX 9070 XT, nothing chosen, after a sign-in" "$(session)" "$on"
is "RX 9070 XT, nothing chosen, Setup Portal shows" "$(portal)" "$shown"
card 0x1002 0x030000 0x7590; is "RX 9060 XT, nothing chosen" "$(session)" "$on"
card 0x1002 0x030000 0x744c; is "RX 7900 XTX, nothing chosen" "$(session)" "not set"; is "RX 7900 XTX, Setup Portal shows" "$(portal)" disable
card 0x10de 0x030000 0x2684; is "GeForce RTX 4090, nothing chosen" "$(session)" "not set"
card 0x1002 0x030000 0x7550
ujust global-fsr4 enable-manifest; is "turned on" "$(session)" 1
ujust global-fsr4 disable; echo "       the file: $(cat "$file" 2>&1)"
if [ "$1" = base ]; then is "turned off again" "$(session)" "not set"; else is "turned off again" "$(session)" 0; fi
is "turned off again, Setup Portal shows" "$(portal)" disable
card 0x8086 0x030000 0x7d67; ujust global-fsr4 disable; card 0x1002 0x030000 0x7550; is "turned off once more while the card was unplugged, and the card is back" "$(session)" "$([ "$1" = base ] && echo "not set" || echo 0)"
card 0x1002 0x030000 0x744c; fresh; ujust global-fsr4 enable-manifest; ujust global-fsr4 disable; is "RX 7900 XTX, turned on and off again" "$(session)" "not set"
fresh; card 0x1002 0x030000 0x7550; mkdir -p "${file%/*}"; echo PROTON_FSR4_UPGRADE=0 >"${file%/*}/50-games.conf"; ujust global-fsr4 set-model fp8
is "off in a file of one's own, then a model chosen with the switch" "$(session)" 0; is "the same, Setup Portal shows" "$(portal)" disable
fresh; mkdir -p "${file%/*}"; printf 'PROTON_FSR4_UPGRADE="/games/amd/fsr/4.1.2/amdxcffx64.dll"\nPROTON_FSR4_MODEL=fp8\n' >"$file"; before=$(cat "$file")
is "a file of one's own chosen before the update" "$(session)" /games/amd/fsr/4.1.2/amdxcffx64.dll
is "the same, as the switch shows it" "$(ujust global-fsr4 status)" enable
[ "$(cat "$file")" = "$before" ] && echo "  ok   and that file is unchanged" || { echo "  BAD  that file was changed"; bad=1; }
exit $bad
