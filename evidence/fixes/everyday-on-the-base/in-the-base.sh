# Test harness (E-291), run inside the unpacked base: the base's own programs read the files of TGOS's everyday fixes. $1 is "base" (without TGOS's files) or "tgos".
export LC_ALL=C.UTF-8 PATH=/usr/bin
as() { setpriv --reuid 1000 --regid 1000 --clear-groups env -i PATH=/usr/bin HOME=/tmp/h XDG_RUNTIME_DIR=/run/user/1000 LC_ALL=C.UTF-8 "$@"; }
mkdir -p /run/user/1000 /tmp/h /run/udev /run/dbus; chown 1000:1000 /run/user/1000 /tmp/h
echo "=== $1"
echo "-- item 1: Plasma Keyboard's pop-up, read as a Plasma session reads its settings (env.sh of the base sets XDG_CONFIG_DIRS)"
kde() { as bash -c '. /etc/xdg/plasma-workspace/env/env.sh; "$@"' bash "$@"; }
key="--file plasmakeyboardrc --group General --key diacriticsPopupEnabled"
echo "   default in the program's own list: $(grep -A3 diacriticsPopupEnabled /usr/share/config.kcfg/plasmakeyboardsettings.kcfg | grep -o '<default>.*</default>')"
echo "   kreadconfig6: [$(kde kreadconfig6 $key --default 'no file sets it')]"
kde kwriteconfig6 $key --type bool true; echo "   after the person turned it on (kwriteconfig6 true): [$(kde kreadconfig6 $key)]"; rm -rf /tmp/h/.config
echo "-- items 3 and 11: the variables of a person's session (systemd's own generator)"
as /usr/lib/systemd/user-environment-generators/30-systemd-environment-d-generator | grep -E "SHADER|KWIN" | sed 's/^/   /'
echo "-- items 4 and 5: NetworkManager --print-config"
NetworkManager --print-config 2>/dev/null | grep -E "^\[main\]|^\[connection|hostname-mode|wifi\.powersave" | sed 's/^/   /'
echo "-- item 14: systemd-coredump's settings"
systemd-analyze cat-config systemd/coredump.conf | grep -E "^# /|^[A-Z[]" | sed 's/^/   /'
echo "-- items 2, 9 and 15: commands from guides"
for c in gamemoderun game-performance prime-run powerprofilesctl; do p=$(command -v $c) && echo "   $c: $p, runs a program: $(as $c bash -c 'echo "yes, exit status 7 is kept"; exit 7' 2>/dev/null; echo $?)" | paste -sd' ' || echo "   $c: not there"; done
echo "-- already handled: what the last file in systemd's order sets"
for k in vm.max_map_count kernel.split_lock_mitigate; do systemd-analyze cat-config sysctl.d | awk -v k="$k" '/^# \//{f=$2} index($0,k)==1{print "   " $0 "  (" f ")"}'; done
systemd-analyze cat-config systemd/system.conf | awk '/^# \//{f=$2} /^DefaultTimeoutStopSec/{print "   " $0 "  (" f ")"}'
if [ "$1" = base ]; then
  echo "-- read, not run: other files of the base that the page names"
  show() { echo "   $1:"; grep -vE '^ *(#|$)' "$1" | sed 's/^/      /'; }
  show /etc/skel/.config/user-tmpfiles.d/discord-rpc.conf; show /etc/systemd/zram-generator.conf; show /usr/share/kde-settings/kde-profile/default/xdg/baloofilerc
  echo "   /usr/bin/switcherooctl:"; grep -E '^title=|cardwire (launch|list)|exit' /usr/bin/switcherooctl | sed 's/^/      /'
  # Not `systemctl is-enabled`: tar wrote the absolute links in /etc/systemd/system as plain files that hold their target.
  for u in cardwired switcheroo-control; do echo "   $u.service: $(ls /usr/lib/systemd/system/$u.service /etc/systemd/system/*.wants/$u.service 2>/dev/null | paste -sd' ' | grep . || echo 'not there')"; done
  echo "   kwin.kcfg: $(grep -A7 'name="XwaylandEavesdrops"' /usr/share/config.kcfg/kwin.kcfg | grep -c 'choice name') choices for XwaylandEavesdrops, default $(grep -A9 'name="XwaylandEavesdrops"' /usr/share/config.kcfg/kwin.kcfg | grep -o '<default>.*</default>'); XwaylandEavesdropsMouse $(grep -A2 'name="XwaylandEavesdropsMouse"' /usr/share/config.kcfg/kwin.kcfg | grep -o '<default>.*</default>')"
  echo "   kglobalacceld: $(ls /usr/lib64/libKGlobalAccelD.so.*.*), releaseHeldKey in it: $(grep -c releaseHeldKey /usr/lib64/libKGlobalAccelD.so.0)"
  echo "   KDE's words in System Settings (the English side of the German catalogues):"
  python3 - <<'P'
import gettext
for name in ("kcmmouse", "kcm_kwinxwayland"):
    for text in gettext.GNUTranslations(open(f"/usr/share/locale/de/LC_MESSAGES/{name}.mo", "rb"))._catalog:
        text = text if isinstance(text, str) else text[0]
        if text.endswith("pointer acceleration") or (name != "kcmmouse" and any(w in text for w in ("istening", "push-to-talk", "steal passwords", "global shortcuts will work", "involving mouse buttons"))):
            print("      " + text.replace("\x04", ": ").replace("\n", " "))
P
  exit 0
fi
echo "-- items 6, 10 and 11: the opt-in helper with the base's Python ($(python3 --version))"
T=/usr/libexec/tgos/tgos-tweak
for t in bluetooth-headset sound-idle software-cursor; do echo "   $t: $(as $T $t on >/dev/null; echo "on $?"), $(as $T $t | head -1)"; done
as /usr/lib/systemd/user-environment-generators/30-systemd-environment-d-generator | grep KWIN | sed 's/^/   the session then has /'
for t in bluetooth-headset sound-idle software-cursor; do as $T $t off >/dev/null; done; echo "   files left after off: [$(find /tmp/h -type f | tr '\n' ' ')]"
