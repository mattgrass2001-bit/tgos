#!/usr/bin/bash
# Reruns the checks of E-110 from the repository's root: the new tests on the real files, on an image with none of the new files (the old image), and against
# mutants of each file (a copy of image/files with one change; the tests read it through TGOS_TEST_IMAGE_FILES). Prints one line per run.
set -u
cd "$(git rev-parse --show-toplevel)"
export PYTHONPATH=src
T=(tests/test_everyday_tweaks.py)
[[ -f tests/test_game_drives.py ]] && T+=(tests/test_game_drives.py)
W=$(mktemp -d)
N=0
trap 'rm -rf "$W"' EXIT
last() { python3 -m pytest -q -p no:cacheprovider "$@" 2>&1 | tail -1; }
echo "== the new test files on this tree"
for t in "${T[@]}"; do printf '%-48s %s\n' "$t" "$(last "$t")"; done
echo "== the same tests on an image without the new files (the old image)"
mkdir "$W/old"
for t in "${T[@]}"; do printf '%-48s %s\n' "$t" "$(TGOS_TEST_IMAGE_FILES=$W/old last "$t")"; done
echo "== mutants: a copy of image/files with one change; every line must say 'failed'"
mutant() {  # name, test file, file below image/files, sed expression
  local d="$W/m$((++N))"; cp -r image/files "$d"; sed -i "$4" "$d/$3"
  cmp -s "image/files/$3" "$d/$3" && { echo "$1: the sed expression changed nothing"; return; }
  printf '%-46s %s\n' "$1" "$(TGOS_TEST_IMAGE_FILES=$d last "$2")"
}
E=tests/test_everyday_tweaks.py; H=usr/libexec/tgos/tgos-tweak; J=usr/share/ublue-os/just/60-custom.just
mutant "bluetooth: autoswitch stays true" $E $H 's/autoswitch-to-headset-profile = false/autoswitch-to-headset-profile = true/'
mutant "bluetooth: setting renamed" $E $H 's/bluetooth.autoswitch-to-headset-profile = false/bluetooth.autoswitch-to-headset = false/'
mutant "sound: timeout 5" $E $H 's/session.suspend-timeout-seconds = 0/session.suspend-timeout-seconds = 5/'
mutant "sound: inputs left out" $E $H '/{ node.name = "~alsa_input.\*" }/d'
mutant "sound: no pattern mark" $E $H 's/"~alsa_output.\*"/"alsa_output.*"/'
mutant "cursor: variable 0" $E $H 's/^KWIN_FORCE_SW_CURSOR=1/KWIN_FORCE_SW_CURSOR=0/'
mutant "no mark line in the files" $E $H 's/^MARK = .*/MARK = "# settings"/'
mutant "foreign files overwritten and removed" $E $H 's/    if s == "foreign":/    if False:/'
mutant "links followed" $E $H 's/    if p.is_symlink():/    if False:/'
mutant "mode 0600" $E $H 's/0o644/0o600/'
mutant "on writes again when it is on" $E $H 's/        if s == "on":/        if False:/'
mutant "off of an absent file is an error" $E $H 's/    if s == "off":/    if False:/'
mutant "relative XDG_CONFIG_HOME accepted" $E $H 's/xdg and os.path.isabs(xdg)/xdg/'
mutant "restarts WirePlumber itself" $E $H 's/^        print(f"Turned on: /        os.system("systemctl --user restart wireplumber")\n&/'
mutant "writes beside the settings folder instead" $E $H 's|return Path(home) / ".config"|return Path(home).parent / "etc"|'
mutant "recipe: typed words reach the shell" $E $J 's/^tgos-tweaks \$NAME="" \$ACTION="":/tgos-tweaks NAME="" ACTION="":/;s|^    exec /usr/libexec/tgos/tgos-tweak "\${args\[@\]}"|    exec /usr/libexec/tgos/tgos-tweak {{ NAME }} {{ ACTION }}|'
mutant "recipe: root allowed" $E $J '/^    (( EUID != 0 ))/d'
mutant "recipe: asks for a password" $E $J 's|^    exec /usr/libexec/tgos/tgos-tweak|    exec pkexec /usr/libexec/tgos/tgos-tweak|'
