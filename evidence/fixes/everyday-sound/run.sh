#!/usr/bin/bash
# Reruns the unit checks of E-290 from the repository's root: the new tests on this tree, on an image without the new files (the old image), and against mutants (a copy of image/files and of
# image/build with one change; every mutant line must say "failed"). A mutant whose sed expression fails or changes nothing is reported as such, and is not a result. About half a minute.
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
grep -vE 'power-profiles|tuned/profiles' image/build/build.sh >"$W/oldbuild/build.sh"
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
B=build/power-profiles.py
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
mutant "script: every driver" $S 's/\$\{driver##\*\/\} == snd_hda_codec_\* && //'
mutant "script: every kind of controller" $S 's/hdaudioC\*; do/*; do/'
mutant "script: also a chip that is on" $S 's/ && \[\[ \$now == auto \]\]//'
mutant "script: no note" $S 's/ && echo "\$\{codec##\*\/\}" >>"\$changed"//'
mutant "script: writes auto" $S 's/echo on >/echo auto >/'
mutant "script: stop writes on" $S 's/echo auto >/echo on >/'
mutant "script: stop puts every chip back" $S 's/^    done <"\$changed"/    done < <(cd "$sysfs\/bus\/hdaudio\/devices" \&\& ls)/'
mutant "script: stop keeps the note" $S '/rm -f/d'
mutant "script: stop needs a note" $S '/\[\[ -e \$changed \]\]/d'
mutant "script: stop does not look whether the chip is there" $S 's/ \|\| ! -e \$sysfs[^ ]*//'
mutant "script: any word starts" $S 's/start\|stop\) "\$1"/stop) stop ;; *) start/'
mutant "script: the exit code of the last write" $S 's/^exit 0/exit 1/'
mutant "script: sh" $S '1s/.*/#!\/bin\/sh/'
mutant "profile: balanced without the base's" $P/tgos-balanced/tuned.conf 's/include=balanced-bazzite,/include=/'
mutant "profile: balanced without the script" $P/tgos-balanced/tuned.conf 's/,tgos-sound-awake//'
mutant "profile: performance includes balanced" $P/tgos-performance/tuned.conf 's/include=throughput-performance-bazzite/include=balanced-bazzite/'
mutant "profile: TuneD's own audio option" $P/tgos-sound-awake/tuned.conf 's/^\[script\]/[audio]\ntimeout=0\n[script]/'
mutant "profile: a fixed path" $P/tgos-sound-awake/tuned.conf 's/\$\{i:PROFILE_DIR\}/\/etc\/tuned/'
mutant "step: changes [battery] too" $B 's/section == "profiles" and //'
mutant "step: only balanced" $B 's/, "performance": \([^)]*\)//'
mutant "step: does not compare with the base" $B 's/if m\[3\] != base:/if False:/'
mutant "step: does not count the lines" $B 's/if sorted\(done\) != sorted\(WANT\):/if False:/'
mutant "step: does not look for the profiles" $B 's/if not \(root \/ .*/if False:/'
mutant "step: writes nothing" $B 's/^    conf\.write_text.*/    change(conf.read_text())/'
mutant "build.sh: the script is not a program" build/build.sh '/profiles\/\*\/script\.sh\) mode=0755/d'
mutant "build.sh: does not run the step" build/build.sh '/^python3 .*power-profiles\.py"$/d'
wait
cat "$W"/[0-9]*.txt
d=$W/mode; mkdir "$d"; cp -r image/files "$d/"; chmod -x "$d/$S"
printf '%-60s %s\n' "the script's file mode" "$(TGOS_TEST_IMAGE_FILES=$d/files last $T)"
