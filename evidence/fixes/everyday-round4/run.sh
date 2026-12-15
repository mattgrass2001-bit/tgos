#!/usr/bin/bash
# Reruns the checks of E-113 from the repository's root: the new tests on the real files, on an image without the new file (the old image), and against mutants
# (a copy of image/files, or of build.sh, with one change; every mutant line must say "failed"). A mutant whose sed expression fails or changes nothing is reported as
# such, and is not a result. Prints one line per run. About a minute.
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
  local d="$W/m$((++N))"; cp -r image/files "$d"
  sed -i "$2" "$d/$S" || { echo "$1: the sed expression failed"; return; }
  cmp -s "image/files/$S" "$d/$S" && { echo "$1: the sed expression changed nothing"; return; }
  printf '%-46s %s\n' "$1" "$(TGOS_TEST_IMAGE_FILES=$d last $T)"
}
mutant "no usage check" 's/^if ((\$# == 0)); then/if false; then/'
mutant "exit status 1 for no program" 's/exit 2/exit 1/'
mutant "the program is not exec'd (status lost)" 's/^exec -- "\$@"$/"$@"; exit 0/'
mutant "the program is not exec'd (same status)" 's/^exec -- "\$@"$/"$@"; exit $?/'
mutant "exec without --" 's/^exec -- "\$@"$/exec "$@"/'
mutant "says nothing" 's/^( echo "game-performance: not part.*$/:/'
mutant "the note does not name the program" 's/starting \$1 as it is/starting as it is/'
mutant "the note is on standard output" 's/starting \$1 as it is\." >&2 )/starting $1 as it is." )/'
mutant "changes the working directory" 's/^exec -- "\$@"$/cd \/; exec -- "$@"/'
mutant "changes the umask" 's/^exec -- "\$@"$/umask 077; exec -- "$@"/'
mutant "sets a variable" 's/^exec -- "\$@"$/export TGOS_X=1; exec -- "$@"/'
mutant "drops LD_PRELOAD" 's/^exec -- "\$@"$/unset LD_PRELOAD; exec -- "$@"/'
mutant "ignores SIGTERM for the program" 's/^exec -- "\$@"$/trap "" TERM; exec -- "$@"/'
mutant "asks a power daemon" 's/^exec -- "\$@"$/powerprofilesctl list >\/dev\/null 2>\&1; exec -- "$@"/'
mutant "sets a sysctl" 's/^exec -- "\$@"$/sysctl -q -w kernel.sched_autogroup_enabled=0; exec -- "$@"/'
mutant "writes a file" 's/^exec -- "\$@"$/echo x > \/tmp\/game-performance-ran; exec -- "$@"/'
mutant "interpreter is sh" '1s/.*/#!\/bin\/sh/'
echo "== mutants of the file mode and of the build"
d="$W/m$((++N))"; cp -r image/files "$d"; chmod -x "$d/$S"
printf '%-46s %s\n' "the file is not executable" "$(TGOS_TEST_IMAGE_FILES=$d last $T)"
R="$W/repo"; mkdir "$R"; cp -r tests image src data "$R"/
bmut() {  # name, sed expression (applied to build.sh in a copy of the repository's folders)
  cp image/build/build.sh "$R/image/build/build.sh"
  sed -i "$2" "$R/image/build/build.sh" || { echo "$1: the sed expression failed"; return; }
  cmp -s image/build/build.sh "$R/image/build/build.sh" && { echo "$1: the sed expression changed nothing"; return; }
  printf '%-46s %s\n' "$1" "$(cd "$R" && python3 -m pytest -q -p no:cacheprovider $T tests/test_gamemoderun_shim.py tests/test_failed_updates.py 2>&1 | tail -1)"
}
bmut "build.sh names only gamemoderun" 's# || \$f == \./usr/bin/game-performance ) \&\&# ) \&\&#'
bmut "build.sh names only game-performance" 's#( \$f == \./usr/bin/gamemoderun || \$f == #( $f == #'
bmut "build.sh does not look for the base's file" 's# \&\& -e "/\${f\#./}" \]\]; then# ]]; then#'
bmut "build.sh looks for the wrong file" 's# \&\& -e "/\${f\#./}" \]\]; then# \&\& -e "/usr/bin/tgos" ]]; then#'
bmut "build.sh installs the stand-in anyway" 's#echo "NOTE: the base ships /\${f\#./}; TGOS.s stand-in is not installed"; continue#echo "NOTE: the base ships /${f\#./}; TGOS stand-in is not installed"#'
bmut "build.sh installs stand-ins as 0644" 's#\./usr/bin/\*|\./usr/libexec/\*) mode=0755 ;;#./usr/libexec/*) mode=0755 ;;#'
