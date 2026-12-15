#!/usr/bin/bash
# Reruns the checks of E-110 and E-111 from the repository's root: the new tests on the real files, on an image with none of the new files (the old image), and against
# mutants of each file (a copy of image/files with one change; the tests read it through TGOS_TEST_IMAGE_FILES). Prints one line per run.
set -u
cd "$(git rev-parse --show-toplevel)"
export PYTHONPATH=src
T=(tests/test_everyday_tweaks.py tests/test_game_drives.py)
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
mutant "links followed" $E $H 's/            if here.is_symlink():/            if False:/'
mutant "mode 0600" $E $H 's/0o644/0o600/'
mutant "on writes again when it is on" $E $H 's/        if s == "on":/        if False:/'
mutant "relative XDG_CONFIG_HOME accepted" $E $H 's/xdg and os.path.isabs(xdg)/xdg/'
mutant "restarts WirePlumber itself" $E $H 's/^        print(f"Turned on: /        os.system("systemctl --user restart wireplumber")\n&/'
mutant "writes beside the settings folder instead" $E $H 's|return Path(home) / ".config"|return Path(home).parent / "etc"|'
mutant "a folder or a pipe at the path is read" $E $H 's/        if not p.is_file():/        if False:/'
mutant "a text that cannot be decoded counts as off" $E $H 's/^    except (OSError, UnicodeDecodeError):/    except (OSError, UnicodeDecodeError) as e:\n        if isinstance(e, UnicodeDecodeError):\n            return "off"/'
mutant "an error while looking (folder not searchable) is not caught" $E $H 's/^    except (OSError, UnicodeDecodeError):/    except UnicodeDecodeError:/'
mutant "off removes the whole folder" $E $H 's/^        path.unlink()/        __import__("shutil").rmtree(path.parent)/'
mutant "a file with our mark counts as ours" $E $H 's/    if have == content(t):/    if have.startswith(MARK):/'
mutant "other line ends read as ours" $E $H 's/p.read_bytes().decode("utf-8")/p.read_text(encoding="utf-8")/'
mutant "a relative HOME accepted" $E $H 's/not home or not os.path.isabs(home)/not home/'
mutant "a failed removal exits 0" $E $H 's/could not remove {path}: {e}", file=sys.stderr)/could not remove {path}: {e}", file=sys.stderr); return 0/'
mutant "list calls a foreign file off" $E $H "s/'off' if s == 'off' else '?'/'off'/"
mutant "a link above the file is written through" $E $H 's/            if here.is_symlink():/            if here == p and here.is_symlink():/'
mutant "temporary file in another folder" $E $H 's/tempfile.mkstemp(dir=p.parent, prefix=p.name + ".")/tempfile.mkstemp(prefix=p.name + ".")/'
mutant "temporary file left behind" $E $H 's/^            os.unlink(tmp)/            pass/'
mutant "a parallel removal is an error" $E $H 's/^    except FileNotFoundError:.*/    except ZeroDivisionError:/'
mutant "recipe: the name is split and expanded" $E $J 's/args+=("\$NAME")/args+=($NAME)/'
mutant "recipe: the arguments are split and expanded" $E $J 's|exec /usr/libexec/tgos/tgos-tweak "\${args\[@\]}"|exec /usr/libexec/tgos/tgos-tweak ${args[@]}|'
mutant "recipe: typed words reach the shell" $E $J 's/^tgos-tweaks \$NAME="" \$ACTION="":/tgos-tweaks NAME="" ACTION="":/;s|^    exec /usr/libexec/tgos/tgos-tweak "\${args\[@\]}"|    exec /usr/libexec/tgos/tgos-tweak {{ NAME }} {{ ACTION }}|'
mutant "recipe: root allowed" $E $J '/^    (( EUID != 0 ))/d'
mutant "recipe: asks for a password" $E $J 's|^    exec /usr/libexec/tgos/tgos-tweak|    exec pkexec /usr/libexec/tgos/tgos-tweak|'

# --- the check of the game drives (E-111) ---
pmutant() {  # name, test file, file below image/files, old text, new text (python string replace; the old text must occur once)
  local d="$W/m$((++N))"; cp -r image/files "$d"
  OLD="$4" NEW="$5" python3 - "$d/$3" <<'PY' || { echo "$1: the text to change was not found exactly once"; return; }
import os, sys
p = sys.argv[1]; s = open(p).read(); old = os.environ["OLD"]
if s.count(old) != 1: sys.exit(1)
open(p, "w").write(s.replace(old, os.environ["NEW"]))
PY
  printf '%-46s %s\n' "$1" "$(TGOS_TEST_IMAGE_FILES=$d last "$2")"
}
G=tests/test_game_drives.py; D=usr/libexec/tgos/tgos-game-drives
mutant "drives: ntfs3 not a Windows format" $G $D 's/NTFS = {"ntfs", "ntfs3", /NTFS = {"ntfs", /'
mutant "drives: fuseblk not recognised" $G $D 's/m.fstype == "fuseblk"/m.fstype == "fuseblkx"/'
mutant "drives: exfat not recognised" $G $D 's/"msdos", "exfat", "fuse.exfat"/"msdos", "fuse.exfat"/'
mutant "drives: read-only only from the mount options" $G $D 's/ro = "ro" in m.options or "ro" in m.super_options/ro = "ro" in m.options/'
mutant "drives: noexec ignored" $G $D 's/if "noexec" in m.options:/if False:/'
mutant "drives: a missing folder passes" $G $D 's/^    elif not os.path.isdir(raw):/    elif False:/'
mutant "drives: links not resolved" $G $D 's/^    real = os.path.realpath(raw)/    real = raw/'
mutant "drives: partial names count as inside a mount" $G $D 's|path.startswith(m.point.rstrip("/") + "/")|path.startswith(m.point)|'
mutant "drives: the earlier mount covers the later" $G $D 's/len(m.point) >= len(best.point)/len(m.point) > len(best.point)/'
mutant "drives: the older list format ignored" $G $D 's/        elif isinstance(value, str) and key.isdigit():/        elif False:/'
mutant "drives: a problem exits with 0" $G $D 's/    return 1 if problems else 0/    return 0/'
mutant "drives: no Steam is a clean bill" $G $D 's/^    if not vdfs:/    if False:/'
mutant "drives: little space is a problem" $G $D 's/out.append(Finding("note", f"Less than/out.append(Finding("problem", f"Less than/'
mutant "drives: the home folder also gets the /var note" $G $D 's|    if raw.startswith("/var/") and not in_home:|    if raw.startswith("/var/"):|'
mutant "drives: write permission not checked" $G $D 's/        if not os.access(raw, os.W_OK | os.X_OK):/        if False:/'
mutant "drives: unmounted drive folder not noticed" $G $D 's/            if m.point in SYSTEM_MOUNTS and/            if False and m.point in SYSTEM_MOUNTS and/'
mutant "drives: Flatpak's list not looked for" $G $D 's|/.var/app/com.valvesoftware.Steam/|/.var/app/x/|'
pmutant "drives: escapes in mount points not read" $G $D '    return re.sub(r"\\([0-7]{3})", lambda m: chr(int(m.group(1), 8)), field)' '    return field'
pmutant "drives: one list counted twice" $G $D '(r := os.path.realpath(c)) not in seen' 'True'
pmutant "drives: an unreadable mount table is a clean bill" $G $D '            print(f"The table of mounts cannot be read ({e}).", file=sys.stderr)
            return None' '            return [Mount("/", "ext4", "none", frozenset(), frozenset())]'
pmutant "drives: a cut list is skipped" $G $D '            print(f"{show(vdf)}: cannot be read as a list of libraries ({e if not isinstance(e, RecursionError) else '"'"'nested too deep'"'"'}).", file=sys.stderr)
            return 2' '            print(f"{show(vdf)}: cannot be read as a list of libraries.", file=sys.stderr)
            continue'
pmutant "drives: it creates a folder" $G $D '        if not os.access(raw, os.W_OK | os.X_OK):' '        os.makedirs(raw + "/steamapps", exist_ok=True)
        if not os.access(raw, os.W_OK | os.X_OK):'
pmutant "drives: escapes of the list not read" $G $D 'lambda e: {"n": "\n", "t": "\t"}.get(e.group(1), e.group(1)), m.group(1))' 'lambda e: e.group(0), m.group(1))'
pmutant "drives: comments of the list read as words" $G $D '|//[^\n]*|' '|'
pmutant "drives: recipe shows an error banner" $G usr/share/ublue-os/just/60-custom.just '[no-exit-message]
check-game-drives:' 'check-game-drives:'
mutant "drives: control characters printed as they are" $G $D 's/^    return "".join(c if c.isprintable() else f"\\\\x{ord(c):02x}" for c in text)/    return text/'
mutant "drives: a byte order mark breaks the list" $G $D 's/encoding="utf-8-sig"/encoding="utf-8"/'
mutant "drives: deep nesting is a traceback" $G $D 's/except (OSError, ValueError, RecursionError) as e:/except (OSError, ValueError) as e:/'
mutant "drives: /var not a system mount" $G $D 's|SYSTEM_MOUNTS = {"/", "/var"}|SYSTEM_MOUNTS = {"/"}|'
mutant "drives: the table is not read again after the folder was looked at" $G $D 's/^            os.path.isdir(lib) /            pass /'
mutant "drives: a note counts as a problem" $G $D 's/problems += sum(f.level == "problem" for f in findings)/problems += len(findings)/'
mutant "drives: /media is not a place for drives" $G $D 's|DRIVE_FOLDERS = ("/mnt/", "/var/mnt/", "/media/", "/run/media/")|DRIVE_FOLDERS = ("/mnt/", "/var/mnt/", "/run/media/")|'
mutant "drives: /run/media is not a place for drives" $G $D 's|DRIVE_FOLDERS = ("/mnt/", "/var/mnt/", "/media/", "/run/media/")|DRIVE_FOLDERS = ("/mnt/", "/var/mnt/", "/media/")|'
mutant "drives: /mnt is not a place for drives" $G $D 's|DRIVE_FOLDERS = ("/mnt/", "/var/mnt/", "/media/", "/run/media/")|DRIVE_FOLDERS = ("/var/mnt/", "/media/", "/run/media/")|'
pmutant "drives: a failing look at the free space is a traceback" $G $D '        except OSError:
            pass
    if raw.startswith' '        except ZeroDivisionError:
            pass
    if raw.startswith'
mutant "drives: a library is a file: not told" $G $D 's/    if os.path.exists(raw) and not os.path.isdir(raw):/    if False:/'
mutant "drives: another person's home counts as ours" $G $D 's|raw.startswith(home.rstrip("/") + "/")|raw.startswith(home)|'
mutant "drives: search permission not asked" $G $D 's/os.W_OK | os.X_OK/os.W_OK/'
mutant "drives: exactly 10 GiB is too little" $G $D 's/use.free < LOW_SPACE/use.free <= LOW_SPACE/'
mutant "drives: fuse.exfat not recognised" $G $D 's/"exfat", "fuse.exfat", "exfat-fuse"}/"exfat"}/'
mutant "drives: control characters in the drive line" $G $D 's/Drive: {show(look)}/Drive: {look}/'
mutant "drives: control characters in a finding" $G $D 's/{show(f.text)}/{f.text}/'
mutant "drives: control characters in the name of the list" $G $D "s/Steam's list: {show(vdf)}/Steam's list: {vdf}/"
mutant "drives: letters other than ASCII hidden" $G $D 's/c if c.isprintable() else/c if c.isascii() and c.isprintable() else/'
mutant "drives: the same folder counted twice" $G $D 's/            if (key := os.path.realpath(lib)) in seen:/            if False:/'
mutant "drives: a list without a library is a clean bill" $G $D 's/^    if not checked:/    if False:/'
mutant "drives: an empty mount table is accepted" $G $D 's/^        if not found:/        if False:/'
mutant "drives: an unclosed quote is read as a path" $G $D 's/        if text\[pos0:m.start()\].strip():/        if False:/'
mutant "drives: an automount entry not noted" $G $D 's/            elif m.fstype == "autofs":/            elif False:/'
mutant "drives: a folder that Steam used is a problem" $G $D 's/level = "note" if os.path.isdir(os.path.join(raw, "steamapps")) else "problem"/level = "problem"/'
pmutant "drives: it writes a probe file" $G $D '        if not os.access(raw, os.W_OK | os.X_OK):' '        Path(raw + "/.probe").write_text("x")
        if not os.access(raw, os.W_OK | os.X_OK):'
pmutant "drives: it touches the folder" $G $D '        if not os.access(raw, os.W_OK | os.X_OK):' '        os.utime(raw)
        if not os.access(raw, os.W_OK | os.X_OK):'
mutant "drives: the message says more than the FAQ" $G $D 's/can cause compatibility problems or data loss/can fail to start or lose data/'
