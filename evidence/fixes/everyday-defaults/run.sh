#!/usr/bin/bash
# Reruns the checks of E-086 from the repository's root: the new tests on the real files, on an image with none of the new files (the old image), and against
# mutants of each file (a copy of image/files with one change; the tests read it through TGOS_TEST_IMAGE_FILES). Prints one line per run.
set -u
cd "$(git rev-parse --show-toplevel)"
export PYTHONPATH=src
T=(tests/test_keyboard_popup_default.py tests/test_gamemoderun_shim.py tests/test_shader_and_wifi_defaults.py tests/test_hostname_default.py)
W=$(mktemp -d)
N=0
trap 'rm -rf "$W"' EXIT
last() { python3 -m pytest -q -p no:cacheprovider "$@" 2>&1 | tail -1; }
echo "== the four new test files on this tree"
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
K=tests/test_keyboard_popup_default.py; G=tests/test_gamemoderun_shim.py; S=tests/test_shader_and_wifi_defaults.py; H=tests/test_hostname_default.py
mutant "keyboard: value true" $K etc/xdg/plasmakeyboardrc 's/=false/=true/'
mutant "keyboard: key locked with [\$i]" $K etc/xdg/plasmakeyboardrc 's/^\[General\]/[General][$i]/'
mutant "keyboard: other key renamed" $K etc/xdg/plasmakeyboardrc 's/diacriticsPopupEnabled/diacriticsPopupEnable/'
mutant "shim: no exec" $G usr/bin/gamemoderun 's/^exec -- "\$@"/"$@"; exit $?/'
mutant "shim: signals ignored" $G usr/bin/gamemoderun 's/^exec -- "\$@"/trap "" TERM HUP; exec -- "$@"/'
mutant "shim: exports variables" $G usr/bin/gamemoderun 's/^exec -- "\$@"/export PROTON_NO_ESYNC=1 DRI_PRIME=1 LD_LIBRARY_PATH=\/tmp; exec -- "$@"/'
mutant "shim: changes directory and umask" $G usr/bin/gamemoderun 's/^exec -- "\$@"/cd \/; umask 077; exec -- "$@"/'
mutant "shim: removes HOME" $G usr/bin/gamemoderun 's/^exec -- "\$@"/exec env -u HOME "$@"/'
mutant "shim: no -- before the program" $G usr/bin/gamemoderun 's/^exec -- "\$@"/exec "$@"/'
mutant "shim: unguarded message" $G usr/bin/gamemoderun 's/ ) || :$/ )/;s/^( echo/echo/;s/ >&2 )$/ >\&2/'
mutant "shim: unquoted arguments" $G usr/bin/gamemoderun 's/^exec -- "\$@"/exec $@/'
mutant "caches: Mesa 1G" $S usr/lib/environment.d/60-tgos-shader-cache.conf 's/=10G/=1G/'
mutant "caches: NVIDIA 1 GiB" $S usr/lib/environment.d/60-tgos-shader-cache.conf 's/=10737418240/=1073741824/'
mutant "caches: unbounded NVIDIA cache" $S usr/lib/environment.d/60-tgos-shader-cache.conf 's/^MESA_SHADER_CACHE_MAX_SIZE=10G/__GL_SHADER_DISK_CACHE_SKIP_CLEANUP=1\n&/'
mutant "wifi: power saving 3" $S usr/lib/NetworkManager/conf.d/90-tgos-wifi-powersave.conf 's/powersave = 2/powersave = 3/'
mutant "wifi: wrong section" $S usr/lib/NetworkManager/conf.d/90-tgos-wifi-powersave.conf 's/^\[connection\]/[device]/'
mutant "hostname: mode default" $H usr/lib/NetworkManager/conf.d/90-tgos-hostname.conf 's/^hostname-mode=none/hostname-mode=default/'
mutant "hostname: mode dhcp" $H usr/lib/NetworkManager/conf.d/90-tgos-hostname.conf 's/^hostname-mode=none/hostname-mode=dhcp/'
mutant "hostname: wrong section" $H usr/lib/NetworkManager/conf.d/90-tgos-hostname.conf 's/^\[main\]/[connection]/'
# Two ways of undoing the hostname setting without touching our file: a file of /etc with the same name (it shadows ours) and a later file.
extra() {  # name, test file, path of the new file below image/files, content
  local d="$W/m$((++N))"; cp -r image/files "$d"; mkdir -p "$(dirname "$d/$3")"; printf '%s\n' "$4" > "$d/$3"
  printf '%-46s %s\n' "$1" "$(TGOS_TEST_IMAGE_FILES=$d last "$2")"
}
extra "hostname: same name in /etc shadows ours" $H etc/NetworkManager/conf.d/90-tgos-hostname.conf $'[main]\nhostname-mode=default'
extra "hostname: a later file says dhcp" $H usr/lib/NetworkManager/conf.d/99-zz.conf $'[main]\nhostname-mode=dhcp'
