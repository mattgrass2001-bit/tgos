#!/usr/bin/bash
# Reruns the unit checks of E-290 from the repository's root: the new tests on this tree, on an image without the new files (the old image), and against mutants (a copy of image/files and of
# image/build with one change; every mutant line must say "failed"). A mutant whose sed expression fails or changes nothing is reported as such, and is not a result. About 30 seconds.
# The runs with the base's own TuneD and WirePlumber are on-the-base.sh.
set -u
cd "$(git rev-parse --show-toplevel)"
export PYTHONPATH=src
T=tests/test_everyday_sound.py
W=$(mktemp -d)
N=0
trap 'rm -rf "$W"' EXIT
last() { python3 -m pytest -q -p no:cacheprovider "$@" 2>&1 | tail -1; }
echo "== the new test file on this tree"
printf '%-60s %s\n' "$T" "$(last $T)"
echo "== the same tests on an image without the new files (the old image), and with a build.sh without the new lines"
mkdir "$W/old" "$W/oldbuild"
grep -vE 'sound-profiles|tuned/profiles' image/build/build.sh >"$W/oldbuild/build.sh"
printf '%-60s %s\n' "$T" "$(TGOS_TEST_IMAGE_FILES=$W/old TGOS_TEST_IMAGE_BUILD=$W/oldbuild last $T)"
echo "== mutants"
mutant() {  # name, file below image/, sed expression
  local n=$((++N)); local d="$W/m$n"
  while (($(jobs -rp | wc -l) >= 4)); do wait -n; done
  {
    mkdir "$d"; cp -r image/files image/build "$d/"
    if ! sed -i -E "$3" "$d/$2"; then echo "$1: the sed expression failed"
    elif cmp -s "image/$2" "$d/$2"; then echo "$1: the sed expression changed nothing"
    else printf '%-60s %s\n' "$1" "$(TGOS_TEST_IMAGE_FILES=$d/files TGOS_TEST_IMAGE_BUILD=$d/build last $T)"; fi >"$W/$(printf %03d "$n").txt"
    rm -rf "$d"
  } &
}
R=files/usr/share/wireplumber/wireplumber.conf.d/60-tgos-controller-sound.conf
P=files/usr/lib/tuned/profiles
S=$P/tgos-sound-awake/script.sh
B=build/sound-profiles.py
mutant "rule: every Sony device" $R 's/_\.\*\(Wireless_Controller\|DUALSHOCK\)//'
mutant "rule: every controller" $R 's/usb-Sony_/usb-/'
mutant "rule: no DualShock adaptor" $R 's/\|DUALSHOCK//'
mutant "rule: only the DualSense" $R 's/Wireless_Controller\|/DualSense_Wireless_Controller|/'
mutant "rule: only the speaker" $R '/alsa_input/d'
mutant "rule: only the microphone" $R '/alsa_output/d'
mutant "rule: the dot is any character" $R 's/\[\.\]/./'
mutant "rule: plain text, not a pattern" $R 's/"~/"/'
mutant "rule: priority as high as other USB devices" $R 's/priority.session = 100/priority.session = 1100/'
mutant "rule: no priority.driver" $R '/priority.driver/d'
mutant "rule: the controller is switched off" $R 's/priority.driver = 100/node.disabled = true/'
mutant "script: HDMI chips too" $S 's/ && \$driver != \*hdmi\*//'
mutant "script: no HDMI chip of Intel only" $S 's/\*hdmi\*/*intelhdmi*/'
mutant "script: only the HDMI chips of the big three left out" $S 's/ && \$driver != \*hdmi\* / \&\& ! $driver =~ (intel|ati|nv)hdmi /'
mutant "script: only Realtek and generic chips" $S 's/== snd_hda_codec_\* &&/== snd_hda_codec_@(alc*|generic) \&\&/'
mutant "script: stop gives up at a chip that is gone" $S 's/\[\[ \$name != hdaudioC\* \|\| ! -e (\S+) \]\]/[[ -e \1 ]] || break; [[ $name != hdaudioC* ]]/'
mutant "script: every driver" $S 's/\$\{driver##\*\/\} == snd_hda_codec_\* && //'
mutant "script: every kind of controller" $S 's/hdaudioC\*; do/*; do/'
mutant "script: also a chip that is on" $S 's/ && \[\[ \$now == auto \]\]//'
mutant "script: no note" $S 's/echo "\$\{codec##\*\/\}" >>"\$changed" && //'
mutant "script: writes auto" $S 's/echo on >/echo auto >/'
mutant "script: stop writes on" $S 's/echo auto >/echo on >/'
mutant "script: stop puts every chip back" $S 's/^    done <"\$changed"/    done < <(cd "$sysfs\/bus\/hdaudio\/devices" \&\& ls)/'
mutant "script: stop keeps the note" $S '/rm -f/d'
mutant "script: stop needs a note" $S '/\[\[ -e \$changed \]\]/d'
mutant "script: stop does not look whether the chip is there" $S 's/ \|\| ! -e \$sysfs[^ ]*//'
mutant "script: any word starts" $S 's/start\|stop\) "\$1"/stop) stop ;; *) start/'
mutant "script: the exit code of the last write" $S 's/^exit 0/exit 1/'
mutant "script: sh" $S '1s/.*/#!\/bin\/sh/'
mutant "script: also on battery" $S '/on_mains" \|\| return/d'
mutant "script: only on battery" $S 's/on_mains" \|\| return/on_mains" \&\& return/'
mutant "script: does not know \"stop full_rollback\"" $S 's/^case \$\{1:-\} in/case ${*:-} in/'
mutant "script: the note keeps only the last chip" $S 's/>>"\$changed"/>"$changed"/'
mutant "script: changes a chip that it could not note" $S 's/>>"\$changed" && echo on/>>"$changed"; echo on/'
mutant "script: another /sys" $S 's/TGOS_SYSFS:-\/sys/TGOS_SYSFS:-\/syss/'
mutant "script: the note in a folder that nobody makes" $S 's/-\/run\/tuned\//-\/run\/tgos-tuned\//'
mutant "script: another program for the battery" $S 's/-\/usr\/bin\/systemd-ac-power/-\/usr\/bin\/on_ac_power/'
mutant "profile: TuneD's own audio option" $P/tgos-sound-awake/tuned.conf 's/^\[script\]/[audio]\ntimeout=0\n[script]/'
mutant "profile: a fixed path" $P/tgos-sound-awake/tuned.conf 's/\$\{i:PROFILE_DIR\}/\/etc\/tuned/'
mutant "step: only balanced" $B 's/, "performance": \([^)]*\)//'
mutant "step: does not compare the setting with the base" $B 's/if \(given := (.*)\) != name:/if (given := \1) == 0:/'
mutant "step: does not compare the include with the base" $B 's/if count != 1 or /if /'
mutant "step: does not count the includes" $B 's/ or len\(re\.findall.*!= 1:/:/'
mutant "step: drops what the base includes" $B 's/\\g<1>\{includes\},/\\g<1>/'
mutant "step: does not look for TGOS's profile" $B 's/if not \(profiles \/ .*/if False:/'
mutant "step: writes the first before it read the second" $B 's/^        new\[conf\] = (.*)/        new[conf] = \1; conf.write_text(new[conf])/'
mutant "step: writes nothing" $B 's/^        conf\.write_text.*/        pass/'
mutant "step: another default root" $B 's/default="\/"/default="\/x"/'
mutant "build.sh: the script is not a program" build/build.sh '/profiles\/\*\/script\.sh\) mode=0755/d'
mutant "build.sh: does not run the step" build/build.sh '/^python3 .*sound-profiles\.py"$/d'
mutant "build.sh: the step after the image checks" build/build.sh '/^python3 .*sound-profiles\.py"$/d; $ a python3 "$CTX\/image\/build\/sound-profiles.py"'
wait
cat "$W"/[0-9]*.txt
d=$W/own; mkdir "$d"; cp -r image/files "$d/"; cp -r "$d/$P/tgos-sound-awake" "$d/$P/tgos-balanced"
printf '%-60s %s\n' "a profile name of TGOS's own" "$(TGOS_TEST_IMAGE_FILES=$d/files last $T)"
d=$W/mode; mkdir "$d"; cp -r image/files "$d/"; chmod -x "$d/$S"
printf '%-60s %s\n' "the script's file mode" "$(TGOS_TEST_IMAGE_FILES=$d/files last $T)"
