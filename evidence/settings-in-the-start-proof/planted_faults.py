"""E-650: plant faults in what the initrd compares and measures (tgos-read-settings.sh, tgos-measure-deployment.sh) and in what K-14 makes
of it, and see whether the tests catch each.
    python3 evidence/settings-in-the-start-proof/planted_faults.py REPO_ROOT [WORD ...]
Each fault changes text that must occur once, in a copy of the checkout of its own; as many run at once as there are processors."""
import os
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(sys.argv[1]).resolve()
PIN = "image/files/usr/lib/dracut/modules.d/99tgos-pin/"
R, M, U = PIN + "tgos-read-settings.sh", PIN + "tgos-measure-deployment.sh", PIN + "tgos-measure-deployment.service"
C, D, S, P = (f"src/tgos/policy/{n}.py" for n in ("checks", "deployment", "settings", "posture"))
TESTS = ["tests/test_settings.py", "tests/test_dashboard_plain.py"]

FAULTS = [
    # --- what the initrd counts
    ("a changed file is not hashed", R, 'both+=("./${key#*/}")', ":"),
    ("a changed file of the same size does not count", R, '[ "${a[n]}" = "${b[n]}" ] || was[', '[ "${a[n]:66}" = "${b[n]:66}" ] || was['),
    ("a file's mode and owner are not compared", R, "'%y:%m:%U:%G:%s/%P\\0%l\\0'", "'%y:0:%U:%G:%s/%P\\0%l\\0'"),
    ("a link's target is not compared", R, '"${was[$key]:-}" = "/${list[n + 1]}" ]; then', '-n "${was[$key]:-}" ]; then'),
    ("a removed file does not count", R, 'changed "$kind" D "/etc$path"', ":"),
    ("a removed file counts although it is ignored", R, '[ "$type" = d ] || ignored "$path" "$type"; then', '[ "$type" = d ]; then'),
    ("an added empty folder counts", R, "                *) continue ;;\n", ""),
    ("a folder with the name of a switch does not count", R, "/system-update|/initrd-release|/bootc-destructive-cleanup|/nologin) ;;", "/nowhere) ;;"),
    ("a file without a kind of its own is lost", R, "    kind=other\n", "    kind=none\n"),
    ("a unit counts as a drop-in", R, "*)  kind=services; [ \"$2\" != l ] || kind=switches ;;", "*)  kind=dropins ;;"),
    ("a start link counts as a service", R, "kind=services; [ \"$2\" != l ] || kind=switches ;;", "kind=services ;;"),
    ("a system bus service counts as a right", R, "containers/systemd/*|dbus-1/system-services/*|", "containers/systemd/*|"),
    ("the updater's settings count as other", R, "|uupd/*|", "|"),
    ("OpenSSL's settings count as other", R, "|pki/tls/*.cnf|", "|"),
    ("the programs' folder below /usr/local is not read", R, "    place - /usr/local usrlocal || bad=1\n", ""),
    ("the extensions are not read", R, '    place extensions /var/lib/extensions lib/extensions "$top" || bad=1\n', ""),
    ("root's own units are not read", R, 'place services "${home% *}/.config/systemd" "${home#* }/.config/systemd" || bad=1', ":"),
    ("a link on the way is followed", R, 'if link_below "$3"; then', "if false; then"),
    ("only the last folder of a path is looked at for a link", R, '    local IFS=/ part="" name\n', '    local part="" name\n'),
    # --- what it leaves out
    ("a link in the place of a file that is passed over does not count", R, '    if [ "$2" = l ]; then\n        case "$1" in /localtime', '    if false; then\n        case "$1" in /localtime'),
    ("the printer service's folder may have any owner", R, '[ "$2" = d:755:0:7 ]; return', "return 0"),
    ("any policy for encryption is the PC's own", R, "/crypto-policies/config)  only='^DEFAULT$' ;;", "/crypto-policies/config)  only='.' ;;"),
    ("what an older version's service wrote counts", R, "/crypto-policies/config)  only='^DEFAULT$' ;;", "/crypto-policies/config)  only='^$' ;;"),
    ("nothing in SELinux's store counts", R, "/selinux/targeted/active/commit_num)", "/selinux/targeted/active/*)"),
    ("how often SELinux's policy was built counts", R, "|/selinux/targeted/active/commit_num)", ")"),
    ("the commands of a printer's driver do not count", R, "|/foomatic/hashes.d/hashes.foomatic-opt-update)  only='^$' ;;", ")  only='^$' ;;\n        /foomatic/hashes.d/hashes.foomatic-opt-update)  only='' ;;"),
    ("a link in the place of the list of drives is no list", R, '[ -e "$SYSROOT/etc/fstab" ] || [ -L "$SYSROOT/etc/fstab" ] || return 0', '[ -e "$SYSROOT/etc/fstab" ] || return 0'),
    ("a drive on a folder that is a link does not count", R, "find_var && drives_on_links && places", "find_var && places"),
    ("a drive's folder is looked for with its blank as a number", R, 'link_below "${below//\\\\040/ }"', 'link_below "$below"'),
    ("every file of the accounts is left out, whatever it says", R, "\naccounts\n", "\n"),
    ("a second account with root's number does not count", R, "! $number =~ ^[1-9][0-9]*$", "! $number =~ ^[0-9]+$"),
    ("an account with the number of one of the version's does not count", R, " || -n ${number_of[/$number]:-} ]]", " ]]"),
    ("a blank before a name hides the line", R, "elif [[ -z $name || $name =~ $odd ||", "elif [[ -z $name ||"),
    ("another number for an account of the version does not count", R, '"${own[/$name]}" = "$number:$group:$home:$shell"', '"${own[/$name]#*:}" = "$group:$home:$shell"'),
    ("another group for an account of the version does not count", R, "own[/$name]=$number:$group:$home:$shell", "own[/$name]=$number:$home:$shell"),
    ("an account of the version in a group does not count", R, '[ "$member" != root ] && changed rights M', '[ "$member" != root ] && : changed rights M'),
    ("another number for a group of the version does not count", R, '|| ${group_of[/$name]:-$number} != "$number" ]]', "]]"),
    ("another home folder for an account of the version does not count", R, '|| changed rights M "/etc/passwd: $name"', "|| :"),
    ("a first start does not count", R, "uninitialized*) changed switches M /etc/machine-id ;;", "uninitialized*) ;;"),
    ("the control group files are left out by name alone", R, '            only="^(\\\\[(Slice|Service)\\\\]|${BASH_REMATCH[2]}=[0-9]+)\\$" ;;', '            only="" ;;'),
    ("the control group files count on every PC", R, "[[ $1 =~ $control ]] || return 1 ", "return 1 "),
    ("any default target is left out", R, '[ "${2%%:*}$3" = l/usr/lib/systemd/system/graphical.target ]; return ;;', "return 0 ;;"),
    ("TuneD's file is left out whatever it says", R, "/modprobe.d/tuned.conf|/sysconfig/network|", "/modprobe.d/tuned.conf)  only='' ;;\n        /sysconfig/network|"),
    ("a carriage return hides a line", R, "[[ $line =~ [^[:print:][:blank:]] ]] && return 1; continue ;;", "continue ;;"),
    ("a zero byte hides a line", R, '&& ! IFS= read -r -d \'\' -n "$2" text < "$SYSROOT/$1"', '&& text=$(tr -d "\\0" < "$SYSROOT/$1")'),
    ("a file that everybody may write is left out", R, "^f:[46][04][04]:", "^f:[0-7]+:"),
    ("the language's file is left out whatever it says", R, 'only="^(LANG|LANGUAGE|LC_[A-Z]+)=$word\\$"', 'only=""'),
    ("the language's values may hold shell code", R, """word='"?[A-Za-z0-9_.,:@()+-]*"?'""", "word='.*'"),
    ("the keyboard's file is left out whatever it says", R, '^(Section "InputClass"|EndSection|', '^(.*|EndSection|'),
    ("the lists of certificates are left out", R, "/pki/ca-trust/extracted/java/cacerts|", "/pki/ca-trust/extracted/*|"),
    ("a type of drive that runs a program does not count", R, "|tmpfs|swap|auto|none)$ ]] || return 1", "|tmpfs|swap|auto|none)$ ]] || :"),
    ("an option that starts a unit does not count", R, "! [[ $option =~ $known ]]; then return 1; fi", "false; then return 1; fi"),
    ("an option written with a character's number does not count", R, 'in *\\\\*) return 1 ;; esac', "in /nowhere) return 1 ;; esac"),
    ("an option on the line of /var does not count", R, 'drive "$type" "$options" && continue\n        fi', "continue\n        fi"),
    ("another key for accounts of systemd's is not read", R, " -o -name *.public )", " )"),
    ("the login screen's own programs are not read", R, 'place programs "${home% *}/.local/share/$below" "${home#* }/.local/share/$below" || bad=1', ":"),
    ("a list of names of any size is written", R, 'ulimit -f "$MAX_LIST" && ', ""),
    ("a way out of the drives' folders does not count", R, r"*/../*|*/..|*\\*) ;;", r"*\\*) ;;"),
    ("any place may be mounted over", R, '        changed mounts A "/etc/fstab: $where"\n', ""),
    # --- what it says when it cannot know
    ("a /var that is not found reads as empty", R, "find_var && drives_on_links && places || for k in", "find_var && places || true; for k in none; do :; done; for k in"),
    ("contents that were not read read as the same", R, "            unread[$kind]=1                            # a read error", "            : # a read error"),
    ("too many names read as none", R, 'mapfile -d \'\' -t list < tree.is\n    [ "${#list[@]}" -le $((2 * MAX_ENTRIES)) ] || unreadable', "mapfile -d '' -t list < tree.is"),
    ("a mount over what is compared is not seen", R, "&& ! covered || unreadable", "|| unreadable"),
    ("a second mount on /etc is not seen", R, '[ "$etc" -gt 1 ]', "false"),
    ("ten changes read as nine", R, "[ \"$n\" -le 9 ] || n=many", "[ \"$n\" -le 9 ] || n=9"),
    ("the list can be read by everybody", R, "umask 077", "umask 022"),
    # --- the measurement
    ("a comparison that hangs holds the start", M, 'timeout -s KILL "$SETTINGS_LIMIT" /usr/libexec/tgos-read-settings', "/usr/libexec/tgos-read-settings"),
    ("a comparison that fails stops the start", M, '/usr/libexec/tgos-read-settings) || settings=""', "/usr/libexec/tgos-read-settings) || exit 1"),
    ("a word with other characters is measured", M, '    *[!a-z0-9:\\;=?-]*) settings="" ;;\n', "    nothing) ;;\n"),
    ("a settings word that cannot be measured is passed over", M, '"$settings" || exit 1', '"$settings" || true'),
    ("a layer over /usr is measured as pinned", M, '[ -z "$covered" ] || measure "tgos-deployment:unpinned:usr-covered"\n', ""),
    ("the system's own mounts come first", U, "Before=initrd-parse-etc.service ", "Before="),
    # --- the verifier
    ("the word is taken in any place", D, "        if len(words) > 1 and words[1].startswith(SETTINGS_PREFIX):", "        words.sort(key=lambda w: (w != ENTER, not w.startswith(SETTINGS_PREFIX)))\n        if len(words) > 1 and words[1].startswith(SETTINGS_PREFIX):"),
    ("a word that stands alone is taken", D, "if posture is not None and (len(words) < 2", "if settings is None and posture is not None and (len(words) < 2"),
    ("K-14 passes where nothing proves the word", C, '    if problems:\n        said = f" The word itself says', '    if False:\n        said = f" The word itself says'),
    ("K-14 passes for a version that no list names", C, '    if not (finding.ok or (ctx.mode == "local" and finding.unlisted)):', "    if False:"),
    ("K-14 passes where a kind was not read", C, "    if unread:\n        return Check(\"K-14\", title, UNKNOWN", "    if False:\n        return Check(\"K-14\", title, UNKNOWN"),
    ("a change is a failure", C, 'return Check("K-14", title, WARN, "measured", seen + st.in_words(changes)', 'return Check("K-14", title, FAIL, "measured", seen + st.in_words(changes)'),
    ("a verifier's result has the names", C, 'listed = ctx.changed_settings if ctx.mode == "local" else None', "listed = ctx.changed_settings"),
    ("the list is shown although it does not fit the numbers", C, "if listed is not None and st.fits(listed, kinds):", "if listed is not None:"),
    ("a word with a kind left out is read", S, 'rf";{k}=([0-9]|many|\\?)" for k in KINDS)', 'rf"(?:;{k}=([0-9]|many|\\?))?" for k in KINDS)'),
    ("a name with control characters is shown as it is", S, '"".join(c if c.isprintable() else "?" for c in name)', "name"),
]


def tried(fault) -> tuple[str, str]:
    name, rel, old, new = fault
    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp) / "repo"
        shutil.copytree(ROOT, copy, symlinks=True, ignore=shutil.ignore_patterns(".git", "evidence", "__pycache__", "research"))
        (copy / "evidence").symlink_to(ROOT / "evidence")
        text = (copy / rel).read_text()
        if text.count(old) != 1:
            return name, f"NOT PLANTED: the text occurs {text.count(old)} times"
        (copy / rel).write_text(text.replace(old, new))
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", *TESTS], cwd=copy, capture_output=True, text=True,
                           env={**os.environ, "PYTHONPATH": "src", "PYTHONDONTWRITEBYTECODE": "1"})
        failed = [line for line in r.stdout.splitlines() if line.startswith(("FAILED", "ERROR"))]
        return name, f"noticed: {failed[0].split(' - ')[0][7:]}" if r.returncode == 1 and failed else "NOT NOTICED" if r.returncode == 0 else f"BROKEN RUN: exit {r.returncode}"


words = sys.argv[2:]
chosen = [f for f in FAULTS if not words or any(w in f[0] for w in words)]
results = []
with ThreadPoolExecutor(os.cpu_count()) as pool:
    for name, said in pool.map(tried, chosen):
        results.append((name, said))
        print(f"{name}: {said}", flush=True)
missed = sum(not said.startswith("noticed") for _, said in results)
print(f"{len(results) - missed} of {len(results)} planted faults noticed")
sys.exit(bool(missed))
