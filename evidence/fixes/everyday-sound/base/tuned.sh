# Test harness (E-290), run inside the unpacked base: its own TuneD and tuned-ppd on a made-up /sys, driven over the D-Bus call that the desktop's power settings use. $1 is the case.
export SYSTEMD_DEVICE_VERIFY_SYSFS=0                          # systemd-ac-power: accept a /sys that is a folder
mkdir -p /run/dbus /run/tuned /run/udev
dbus-daemon --system --fork --nopidfile
SYS=/sys/bus/hdaudio/devices
P="org.freedesktop.UPower.PowerProfiles /org/freedesktop/UPower/PowerProfiles org.freedesktop.UPower.PowerProfiles ActiveProfile"
st() {
  echo "$1: desktop $(busctl --system get-property $P 2>/dev/null | cut -c3-), $(tuned-adm active 2>/dev/null | head -1), TuneD applies it: $(busctl --system call com.redhat.tuned /Tuned com.redhat.tuned.control is_running 2>/dev/null | cut -c3-), saved: $(cat /etc/tuned/active_profile)"
  echo "   power_save=$(cat /sys/module/snd_hda_intel/parameters/power_save) board=$(cat $SYS/hdaudioC0D0/power/control) board-hdmi=$(cat $SYS/hdaudioC0D2/power/control) graphics-hdmi=$(cat $SYS/hdaudioC1D0/power/control) note=[$(tr '\n' ' ' 2>/dev/null </run/tuned/tgos-sound-awake)]"
}
up() { for _ in $(seq 40); do busctl --system status "$1" >/dev/null 2>&1 && return; sleep .25; done; echo "$1 did not start"; }
choose() { busctl --system set-property $P s "$1"; sleep 1.5; st "chosen $1"; }
mains() { echo "$1" >/sys/class/power_supply/AC/online; }
begin() {
  tuned -D -l /run/tuned.log -P >/run/tuned.out 2>&1 & t=$!
  up com.redhat.tuned
  tuned-ppd -D -l /run/ppd.log >/run/ppd.out 2>&1 & p=$!
  up org.freedesktop.UPower.PowerProfiles; sleep 2
  st "started"
}
finish() { kill $p; sleep .5; kill $t; sleep 2; echo "after TuneD ended:"; st "  "; }
case $1 in
new)
  echo "== a new PC without a battery"; begin
  choose performance; choose power-saver; choose balanced
  echo "TuneD's log of the last switch:"; grep -nE "snd_hda_intel|calling script" /run/tuned.log | tail -5 | cut -c1-200 | sed 's/^/   /'
  echo "error lines of TuneD that name TGOS's script: $(grep -i error /run/tuned.log | grep -c tgos)"
  finish ;;
laptop)                                                       # tuned-ppd learns of the battery from UPower, which does not run here: the battery's profile is chosen by its name
  echo "== a laptop"; mkdir -p /sys/class/power_supply/{AC,BAT0}
  printf 'Mains\n' >/sys/class/power_supply/AC/type; printf 'Battery\n' >/sys/class/power_supply/BAT0/type; echo Discharging >/sys/class/power_supply/BAT0/status; echo 1 >/sys/class/power_supply/BAT0/present; echo System >/sys/class/power_supply/BAT0/scope
  for x in AC BAT0; do : >/sys/class/power_supply/$x/uevent; ln -sfn ../../../class/power_supply /sys/class/power_supply/$x/subsystem; done
  mains 1; begin
  mains 0; tuned-adm profile balanced-battery-bazzite; sleep 1; st "unplugged, the battery's profile"
  choose performance
  mains 1; sleep 1; st "plugged in, no change of the setting"
  choose balanced
  mains 0; st "unplugged, no change of the profile"
  finish; rm -r /sys/class/power_supply ;;
off)
  echo "== the owner turned the fix off with an empty profile of the same name in /etc/tuned/profiles"
  mkdir -p /etc/tuned/profiles/tgos-sound-awake; echo "[main]" >/etc/tuned/profiles/tgos-sound-awake/tuned.conf
  begin; finish; rm -r /etc/tuned/profiles/tgos-sound-awake ;;
leave)
  echo "== the PC changes to an image without TGOS's profile (stock Bazzite, an older TGOS): /etc stays, /usr is the base's"
  rm -r /usr/lib/tuned/profiles; cp -a /wptest/base-profiles /usr/lib/tuned/profiles
  begin; choose performance; finish; begin; finish ;;
esac
