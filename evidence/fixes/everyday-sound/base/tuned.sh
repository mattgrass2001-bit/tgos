# Test harness (E-290), run inside the unpacked base: its own TuneD and tuned-ppd on a made-up /sys, driven over the D-Bus call that the desktop's power settings use.
export SYSTEMD_DEVICE_VERIFY_SYSFS=0
mkdir -p /run/dbus /run/tuned /run/udev
dbus-daemon --system --fork --nopidfile
SYS=/sys/bus/hdaudio/devices
st() { echo "   power_save=$(cat /sys/module/snd_hda_intel/parameters/power_save) board=$(cat $SYS/hdaudioC0D0/power/control) board-hdmi=$(cat $SYS/hdaudioC0D2/power/control) graphics-hdmi=$(cat $SYS/hdaudioC1D0/power/control) note=[$(tr '\n' ' ' 2>/dev/null </run/tuned/tgos-sound-awake)]"; }
up() { for _ in $(seq 40); do busctl --system status "$1" >/dev/null 2>&1 && return; sleep .25; done; echo "$1 did not start"; }
P="org.freedesktop.UPower.PowerProfiles /org/freedesktop/UPower/PowerProfiles org.freedesktop.UPower.PowerProfiles ActiveProfile"
if [ "$1" = update ]; then
  echo "== a PC that comes from a version without TGOS's profiles, with \"performance\" chosen there"
  echo throughput-performance-bazzite >/etc/tuned/active_profile; echo manual >/etc/tuned/profile_mode; echo performance >/etc/tuned/ppd_base_profile
elif [ "$1" = off ]; then
  echo "== a PC whose owner turned the fix off with a profile of the same name in /etc/tuned/profiles"
  echo balanced >/etc/tuned/ppd_base_profile; mkdir -p /etc/tuned/profiles/tgos-sound-awake; echo "[main]" >/etc/tuned/profiles/tgos-sound-awake/tuned.conf
else
  echo "== a new PC"; echo "before TuneD starts:"; st
fi
tuned -D -l /run/tuned.log -P >/run/tuned.out 2>&1 & t=$!
up com.redhat.tuned
tuned-ppd -D -l /run/ppd.log >/run/ppd.out 2>&1 & p=$!
up org.freedesktop.UPower.PowerProfiles; sleep 2
echo "started: desktop $(busctl --system get-property $P), TuneD: $(tuned-adm active | head -1)"; st
if [ "$1" = new ]; then
  for x in performance power-saver balanced; do
    busctl --system set-property $P s $x; sleep 1.5
    echo "chosen $x: TuneD: $(tuned-adm active | head -1)"; st
  done
  echo "TuneD's log of the last switch:"; grep -nE "snd_hda_intel|calling script.*tgos" /run/tuned.log | tail -4 | cut -c1-200 | sed 's/^/   /'
  echo "error lines of TuneD that name TGOS's script: $(grep -i error /run/tuned.log | grep -c tgos)"
fi
kill $p; sleep .5; kill $t; sleep 2; echo "after TuneD stopped:"; st
