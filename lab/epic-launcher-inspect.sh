#!/usr/bin/env bash
# Static inspection of Epic's official Epic Games Launcher AppImage (Linux preview) - how does it bring the EAC
# service onto a system, and what does it expect from the OS? Nothing is executed: the AppImage's squashfs payload is
# located from the ELF header and unpacked with unsquashfs into an isolated directory, then file names, desktop/unit/
# polkit/script files and plain-text references are listed. No disassembly, no account, no sign-in.
#
#   lab/epic-launcher-inspect.sh            -> evidence/M7/eac/epic-launcher-appimage.txt
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
need curl python3 unsquashfs sha256sum
URL=https://launcher-public-service-prod06.ol.epicgames.com/launcher/api/installer/download/EpicGamesLauncher-x86_64.AppImage
W="$LAB_ROOT/vendor/epic"
EV="$REPO/evidence/M7/eac"
mkdir -p "$W" "$EV"
{
echo "# Epic Games Launcher AppImage, static inspection ($(date -u +%FT%TZ)); source $URL"
cd "$W"
if [[ ! -s EpicGamesLauncher-x86_64.AppImage ]]; then
  curl -fsSL --proto '=https' --proto-redir '=https' --tlsv1.2 -D headers.txt -o EpicGamesLauncher-x86_64.AppImage "$URL"
fi
grep -i -E '^(HTTP|location|content-length|last-modified|etag)' headers.txt 2>/dev/null | tr -d '\r'
ls -la EpicGamesLauncher-x86_64.AppImage; sha256sum EpicGamesLauncher-x86_64.AppImage
# AppImage type 2 = ELF runtime followed by a squashfs image; its offset is the end of the ELF section header table.
off=$(python3 -I - EpicGamesLauncher-x86_64.AppImage <<'EOF'
import struct, sys
d = open(sys.argv[1], "rb").read(64)
assert d[:4] == b"\x7fELF" and d[4] == 2, "not a 64-bit ELF"
assert d[8:11] == b"AI\x02", "no AppImage type-2 magic"
e_shoff, = struct.unpack_from("<Q", d, 0x28); e_shentsize, e_shnum = struct.unpack_from("<HH", d, 0x3A)
print(e_shoff + e_shentsize * e_shnum)
EOF
)
echo "squashfs offset: $off"
rm -rf root; unsquashfs -q -o "$off" -d root EpicGamesLauncher-x86_64.AppImage >/dev/null
echo; echo "## top level"; ls -la root | head -40
echo; echo "## size by top-level entry"; du -sh root/* 2>/dev/null | sort -h | tail -15
echo; echo "## desktop entries, AppRun"; ls root/*.desktop 2>/dev/null; cat root/*.desktop 2>/dev/null | head -20
file root/AppRun 2>/dev/null; head -c 2000 root/AppRun 2>/dev/null | grep -a -v '^\s*$' | head -40
echo; echo "## files whose NAME mentions anti-cheat / EAC / service / polkit / systemd"
find root -iname '*easyanticheat*' -o -iname '*eac*' -o -iname '*anticheat*' -o -iname '*.service' -o -iname '*.socket' \
  -o -iname '*polkit*' -o -iname '*.policy' -o -iname '*pkexec*' -o -iname '*.rules' 2>/dev/null | head -40
echo; echo "## text files that mention the EAC service, pkexec, systemctl or polkit (names only)"
grep -r -l -I -i -E 'easyanticheat|eos_setup|pkexec|systemctl|polkit' root 2>/dev/null | head -30
echo; echo "## lines with those words in scripts/configs (max 60)"
grep -r -h -I -i -E 'easyanticheat|eos_setup|pkexec|systemctl|polkit' root --include='*.sh' --include='*.json' \
  --include='*.ini' --include='*.conf' --include='*.desktop' --include='*.service' --include='*.policy' 2>/dev/null \
  | cut -c1-200 | head -60
echo; echo "## printable strings in binaries mentioning the EAC service installer or its URL (max 40)"
find root -type f -size +1k \( -perm -u+x -o -name '*.so*' \) 2>/dev/null | while read -r f; do
  strings -n 8 "$f" 2>/dev/null | grep -i -E 'easyanticheat_eos_setup|modules-cdn\.eac|install standalone|/usr/lib/systemd|/etc/systemd|pkexec' \
    | sed "s|^|$(basename "$f"): |" ; done | sort -u | cut -c1-200 | head -40
} 2>&1 | tee "$EV/epic-launcher-appimage.txt"
