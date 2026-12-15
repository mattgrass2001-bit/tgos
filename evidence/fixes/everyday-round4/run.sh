#!/usr/bin/bash
# Reruns the checks of E-113 from the repository's root: the new tests on the real files, on an image without the new file (the old image), and against mutants
# (a copy of image/files, or of build.sh, with one change; every line must say "failed"). Prints one line per run. About two minutes.
set -u
cd "$(git rev-parse --show-toplevel)"
export PYTHONPATH=src
T=tests/test_game_performance_shim.py
S=usr/bin/game-performance
W=$(mktemp -d)
N=0
trap 'rm -rf "$W"' EXIT
last() { python3 -m pytest -q -p no:cacheprovider "$@" 2>&1 | tail -1; }
echo "== the new test file on this tree"
printf '%-46s %s\n' "$T" "$(last $T)"
echo "== the same tests on an image without the new file (the old image)"
mkdir "$W/old"
printf '%-46s %s\n' "$T" "$(TGOS_TEST_IMAGE_FILES=$W/old last $T)"
echo "== mutants of the script: a copy of image/files with one change"
mutant() {  # name, sed expression
  local d="$W/m$((++N))"; cp -r image/files "$d"; sed -i "$2" "$d/$S"
  cmp -s "image/files/$S" "$d/$S" && { echo "$1: the sed expression changed nothing"; return; }
  printf '%-46s %s\n' "$1" "$(TGOS_TEST_IMAGE_FILES=$d last $T)"
}
mutant "no check that a performance profile exists" 's/^    \&\& timeout 5 powerprofilesctl list.*$//'
mutant "no trial hold before the game" 's/^    \&\& timeout 5 powerprofilesctl launch.*; then$/; then/'
mutant "the trial starts the game itself" 's/-- true >/-- "$@" >/'
mutant "the hold is for the power-saver profile" 's/launch -p performance/launch -p power-saver/g'
mutant "no reason given to the daemon" 's/ -r "\$reason"//g'
mutant "the profile is set, not held" 's/exec powerprofilesctl launch -p performance -r "\$reason" -- "\$@"/powerprofilesctl set performance; exec "$@"/'
mutant "the game is not exec'd under the hold (status lost)" 's/exec powerprofilesctl launch -p performance -r "\$reason" -- "\$@"/powerprofilesctl launch -p performance -r "$reason" -- "$@"; exit 0/'
mutant "no timeout on the question for profiles" 's/timeout 5 powerprofilesctl list/powerprofilesctl list/'
mutant "no timeout on the trial hold" 's/timeout 5 powerprofilesctl launch/powerprofilesctl launch/'
mutant "no usage check" 's/^if ((\$# == 0)); then/if false; then/'
mutant "exit status 1 for no program" 's/exit 2/exit 1/'
mutant "the fallback does not use exec" 's/^exec -- "\$@"$/"$@"; exit $?/'
mutant "the fallback uses exec without --" 's/^exec -- "\$@"$/exec "$@"/'
mutant "the fallback says nothing" 's/^( echo "game-performance: no performance.*$/:/'
mutant "the fallback note does not name the program" 's/starting \$1 as it is/starting as it is/'
mutant "the script writes a file" 's/^reason="TGOS game-performance"$/reason="TGOS game-performance"; echo x > \/tmp\/game-performance-ran/'
mutant "the script sets a sysctl" 's/^reason=.*$/&; sysctl -q -w kernel.sched_autogroup_enabled=0/'
mutant "the question for profiles is not asked (list)" 's/^if timeout 5 powerprofilesctl list.*$/if true \/'
mutant "interpreter is sh" '1s/.*/#!\/bin\/sh/'
echo "== mutants of the file mode and of the build"
d="$W/m$((++N))"; cp -r image/files "$d"; chmod -x "$d/$S"
printf '%-46s %s\n' "the file is not executable" "$(TGOS_TEST_IMAGE_FILES=$d last $T)"
R="$W/repo"; mkdir "$R"; cp -r tests image src data "$R"/
bmut() {  # name, sed expression (on a copy of the repository's folders, so that build.sh is changed there)
  cp image/build/build.sh "$R/image/build/build.sh"; sed -i "$2" "$R/image/build/build.sh"
  cmp -s image/build/build.sh "$R/image/build/build.sh" && { echo "$1: the sed expression changed nothing"; return; }
  printf '%-46s %s\n' "$1" "$(cd "$R" && python3 -m pytest -q -p no:cacheprovider $T tests/test_gamemoderun_shim.py 2>&1 | tail -1)"
}
bmut "build.sh lists only gamemoderun" 's#\./usr/bin/gamemoderun|\./usr/bin/game-performance)#./usr/bin/gamemoderun)#'
bmut "build.sh lists only game-performance" 's#\./usr/bin/gamemoderun|\./usr/bin/game-performance)#./usr/bin/game-performance)#'
bmut "build.sh does not look for the base's file" 's#if \[\[ -e "/\${f\#./}" \]\]; then#if false; then#'
bmut "build.sh does not skip the file" 's#echo "NOTE: the base ships /\${f\#./}; TGOS.s stand-in is not installed"; continue#echo "NOTE: the base ships /${f\#./}; TGOS stand-in is not installed"#'
bmut "build.sh installs stand-ins as 0644" 's#\./usr/bin/\*|\./usr/libexec/\*) mode=0755 ;;#./usr/libexec/*) mode=0755 ;;#'
