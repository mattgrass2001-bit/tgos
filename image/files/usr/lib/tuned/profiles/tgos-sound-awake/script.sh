#!/usr/bin/bash
# TGOS: keep the PC's own analog sound chip (an HD-audio codec) awake while the PC runs on mains power (docs/linux-annoyances.md, item 18; D-145).
#
# The kernel powers such a chip down when it was not used for a while: after 1 second by the setting of the base's kernel, after 10 by TuneD's profile "balanced". The
# kernel's documentation says "you might hear click noise/pop when changing the power state", and some people report it.
# TuneD runs this script with "start" when a profile that includes tgos-sound-awake begins, and with "stop" (and "full_rollback" after it) when it ends.
#
# Only the chips of the driver snd_hda_intel (hdaudioC*), and not the sound part of a graphics card or of a processor's graphics (the drivers
# snd_hda_codec_*hdmi*): keeping that one awake can keep the whole graphics card awake, also while the monitor sleeps (KI-81). TuneD's own option for
# this ([audio] timeout=0) cannot leave them out.

sysfs=${TGOS_SYSFS:-/sys}
changed=${TGOS_SOUND_STATE:-/run/tuned/tgos-sound-awake}          # the chips that this script switched to "on", one name a line
on_mains=${TGOS_ON_MAINS:-/usr/bin/systemd-ac-power}              # succeeds on mains power, and on a PC without a battery

start() {
    local codec driver now
    "$on_mains" || return 0                                       # on battery Bazzite's balanced-battery-bazzite starts this script too
    for codec in "$sysfs"/bus/hdaudio/devices/hdaudioC*; do
        driver=$(readlink -- "$codec/driver") || continue
        [[ ${driver##*/} == snd_hda_codec_* && $driver != *hdmi* ]] || continue
        # A chip that is "on" already stays as it is and is not noted: the kernel keeps some boards awake itself (its power_save_denylist).
        read -r now <"$codec/power/control" && [[ $now == auto ]] || continue
        echo "${codec##*/}" >>"$changed" && echo on >"$codec/power/control"      # noted first: a chip without a note would never be given back
    done
}

stop() {
    local name
    [[ -e $changed ]] || return 0
    while read -r name; do
        [[ $name != hdaudioC* || ! -e $sysfs/bus/hdaudio/devices/$name ]] || echo auto >"$sysfs/bus/hdaudio/devices/$name/power/control"
    done <"$changed"
    rm -f -- "$changed"
}

case ${1:-} in
    start|stop) "$1" ;;
esac
exit 0
