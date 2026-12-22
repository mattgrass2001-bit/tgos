#!/usr/bin/bash
# 1.0 edge case 5.2: a user name with accents, spaces or another script. names.sh ROOT_OF_AN_UNPACKED_IMAGE, as root on a throwaway machine.
# First what the image's own useradd takes, then TGOS's programs for a person in a home folder with such a name, in three locales.
set -uo pipefail
cd "$(dirname "$0")/../../.."
R=$1
for n in 'jürgen' 'max muster' 'юзер'; do echo "useradd '$n': $(chroot "$R" useradd -M "$n" 2>&1)"; done
T=$(mktemp -d); H="$T/Jürgen Müller жук"; S="$H/.local/share/Steam"
mkdir -p "$S/steamapps/common/Spiel ü" "$S/config" "$H/.config"
printf '"libraryfolders"\n{\n\t"0"\n\t{\n\t\t"path"\t\t"%s"\n\t\t"apps"\n\t\t{\n\t\t\t"1172470"\t\t"1"\n\t\t}\n\t}\n}\n' "$S" | tee "$S/steamapps/libraryfolders.vdf" >"$S/config/libraryfolders.vdf"
printf '"AppState"\n{\n\t"appid"\t\t"1172470"\n\t"name"\t\t"Apex Legends"\n\t"installdir"\t\t"Spiel ü"\n}\n' >"$S/steamapps/appmanifest_1172470.acf"
chown -R 1234:1234 "$T"; chmod 755 "$T"
for l in C C.UTF-8 POSIX; do
  as=(setpriv --reuid 1234 --regid 1234 --clear-groups env -u XDG_CONFIG_HOME -u XDG_DATA_HOME HOME="$H" LC_ALL="$l" PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 python3)
  "${as[@]}" -m tgos games >"$T/games" 2>&1; echo "$l: tgos games ends with $?, finds the game: $(grep -c 'Apex Legends' "$T/games")"
  "${as[@]}" image/files/usr/libexec/tgos/tgos-game-drives >"$T/drives" 2>&1; echo "$l: tgos-game-drives ends with $?: $(grep -c 'Nothing wrong found' "$T/drives") library without a fault"
  for a in on off; do "${as[@]}" image/files/usr/libexec/tgos/tgos-tweak sound-idle $a >/dev/null 2>&1; echo "$l: tgos-tweak sound-idle $a ends with $?, $(find "$H/.config" -name '*.conf' | wc -l) file"; done
done
