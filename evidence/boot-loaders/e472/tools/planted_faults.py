"""E-472: plant faults in tgos-boot-loader-update, its drop-in, build.sh's checks and SB-5, and see whether the tests catch each.
    python3 evidence/boot-loaders/e472/tools/planted_faults.py REPO_ROOT [WORD ...]
Each fault changes text that must occur once; the files are put back after each run."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(sys.argv[1])
S = "image/files/usr/libexec/tgos/tgos-boot-loader-update"
D = "image/files/usr/lib/systemd/system/bootloader-update.service.d/30-tgos-update.conf"
B = "image/build/build.sh"
M = "src/tgos/policy/measured.py"
C = "src/tgos/policy/checks.py"


def one(rel, old, new):
    return [(rel, old, new)]


FAULTS = [
    # --- the script ---
    ("the check is always skipped", one(S, "if only_grub_changes; then", "if true; then")),
    ("the check is never skipped", one(S, "if only_grub_changes; then", "if false; then")),
    ("an unmounted partition is read", one(S, '    mountpoint -q "$esp" && [[ $(stat', '    true && [[ $(stat')),
    ("bootupctl's flag is not looked for", one(S, "    bootupctl update --help 2>/dev/null | grep -q -- '--skip-ms-2023-cert-check' || return 1\n", "")),
    ("case is told apart on the partition", one(S, "        key=${key,,}\n        [[ $key == efi/*/* ]]", "        [[ ${key,,} == efi/*/* ]]")),
    ("two names for one file on the partition are taken", one(S, "        [[ -z ${have[$key]+x} ]] || return 1\n        have[$key]=$f", "        have[$key]=$f")),
    ("find's failure is not seen", one(S, "    [[ ${#files[@]} -gt 1 && ${files[-1]} == find:0 ]] || return 1", "    [[ ${#files[@]} -gt 1 ]] || return 1")),
    ("a link in the update is followed", one(S, "        [[ -f $f && ! -L $f && ${f#", "        [[ -f $f && ${f#")),
    ("a file outside the layout is taken", one(S, r"=~ ^([^/]+)/([^/]+)/EFI/([^/]+)/([^/]+)$ ]] || return 1", r"=~ ^([^/]+)/([^/]+)/EFI/([^/]+)/(.+)$ ]] || continue")),
    ("two versions of a component are taken", one(S, '        [[ -z ${version[$comp]+x} || ${version[$comp]} == "${BASH_REMATCH[2]}" ]] || return 1\n', "")),
    ("a file brought twice is taken", one(S, "        [[ -z ${brought[$key]+x} ]] || return 1\n        brought[$key]=1", "        brought[$key]=1")),
    ("every component may change", one(S, "        if [[ $comp == grub2 && $name == grub*.efi", "        if [[ $name == *.efi")),
    ("any file of GRUB's component may change", one(S, "        if [[ $comp == grub2 && $name == grub*.efi && $name != *shim* && $name != boot* ]]; then",
                                                     "        if [[ $comp == grub2 ]]; then")),
    ("a GRUB file named like a shim may change", one(S, " && $name != *shim* && $name != boot* ]]; then", " ]]; then")),
    ("the bytes are not compared", one(S, '        cmp -s -- "$f" "${have[$key]}" || return 1\n    done', "    done")),
    ("a shim the update does not bring is taken", one(S, "&& -z ${brought[$key]+x} ]] && return 1\n", "&& -z ${brought[$key]+x} ]] && :\n")),
    ("only shim*.efi counts as a shim on the partition", one(S, "($name == shim*.efi || $name == boot*.efi)", "$name == shim*.efi")),
    ("only the update's own folders are looked at, and none", one(S, "        [[ -n ${dirs[$dir]+x} && ($name", "        [[ -z ${dirs[$dir]+x} && ($name")),
    ("the flag is not passed", one(S, "    exec bootupctl update --skip-ms-2023-cert-check\n", "    exec bootupctl update\n")),
    ("another file system than FAT is taken", one(S, ' && [[ $(stat -f -c %T -- "$esp" 2>/dev/null) == msdos && -d $new', " && [[ -d $new")),
    ("a state that cannot be read is taken", one(S, "    [[ ${#tracked[@]} -gt 2 && ${tracked[-1]} == state:0 ]] || return 1\n", "")),
    ("a state without the sentinel is taken", one(S, "    [[ ${#tracked[@]} -gt 2 && ${tracked[-1]} == state:0 ]] || return 1", "    [[ ${#tracked[@]} -gt 2 ]] || return 1")),
    ("a malformed checksum in the state is taken", one(S, ' and re.fullmatch(r"sha512:[0-9a-f]{128}", v["sha512"])', "")),
    ("a tracked path the update lacks is taken", one(S, "        [[ -n ${exact[$key]+x} ]] || return 1\n", "        :\n")),
    ("tracked paths are compared in lower case", one(S, "        exact[${BASH_REMATCH[3]}/${BASH_REMATCH[4]}]=1", "        exact[$dir/$name]=1")),
    ("a GRUB put there by hand is replaced", one(S, "            [[ \"sha512:$(sha512sum", "            true || [[ \"sha512:$(sha512sum")),
    ("a file that cannot be compared is taken", one(S, '        cmp -s -- "$f" "${have[$key]}" || return 1\n    done', '        cmp -s -- "$f" "${have[$key]}" || [[ $? == 2 ]] || return 1\n    done')),
    # --- the drop-in and build.sh ---
    ("the drop-in keeps the base's command", one(D, "ExecStart=\nExecStart=/usr/libexec", "ExecStart=/usr/libexec")),
    ("the drop-in sorts after the base's migration", [(D, "ExecStart=", "ExecStart=")]),   # placeholder: renamed below
    ("the drop-in does not wait for /boot/efi", one(D, "[Unit]\nWantsMountsFor=/boot/efi\n", "[Unit]\n")),
    ("build.sh does not check the base's command", one(B, '[[ "$(grep -c \'^ExecStart=\' "$u")" == 1 ]] && grep -qx \'ExecStart=/usr/bin/bootupctl update\' "$u" ||', "true ||")),
    ("build.sh does not check later drop-ins", one(B, '  if [[ "${d##*/}" > 30-tgos-update.conf ]] && grep -qx \'ExecStart=\' "$d"; then', "  if false; then")),
    ("build.sh does not check drop-ins before TGOS's", one(B, """  if [[ "${d##*/}" < 30-tgos-update.conf ]] && grep -q '^ExecStart=' "$d"; then""", "  if false; then")),
    ("build.sh does not check the tools", one(B, "type cmp cut find grep mountpoint python3 sha512sum stat >/dev/null\n", "")),
    ("build.sh does not check bootupctl's flag", one(B, "grep -q -- '--skip-ms-2023-cert-check' <<< \"$(/usr/bin/bootupctl update --help)\" ||", "true ||")),
    # --- SB-5 ---
    ("db is not read", one(M, "                mb.db_uefi_ca_2023, mb.db_unread = db_holds_uefi_ca_2023(v.data)\n", "")),
    ("any 2023 certificate counts", one(M, "sbcerts.microsoft_cert(sl, entry) is sbcerts.BY_ID[\"uefi-2023\"]", "sbcerts.microsoft_cert(sl, entry) is not None")),
    ("a db that cannot be read is taken as lacking it", one(M, "        return None, cut(f\"it is not a valid signature list ({e})\", DB_TEXT_LIMIT)",
                                                          "        return False, cut(f\"it is not a valid signature list ({e})\", DB_TEXT_LIMIT)")),
    ("too many entries are read anyway", one(M, "        lists = uefi.parse_signature_lists(data, DB_MAX_ENTRIES)", "        lists = uefi.parse_signature_lists(data, 1 << 20)")),
    ("SB-5 says it without Secure Boot", one(C, "SB5_NO_UEFI_CA_2023 if mb.secure_boot and mb.db_uefi_ca_2023 is False", "SB5_NO_UEFI_CA_2023 if mb.db_uefi_ca_2023 is False")),
    ("SB-5 says it when db was not read", one(C, "SB5_NO_UEFI_CA_2023 if mb.secure_boot and mb.db_uefi_ca_2023 is False", "SB5_NO_UEFI_CA_2023 if mb.secure_boot and not mb.db_uefi_ca_2023")),
    ("SB-5 never says it", one(C, "SB5_NO_UEFI_CA_2023 if mb.secure_boot and mb.db_uefi_ca_2023 is False", "SB5_NO_UEFI_CA_2023 if False")),
    ("SB-5's evidence lacks the finding", one(C, '        evidence["db_holds_microsoft_uefi_ca_2023"] = mb.db_uefi_ca_2023\n', "")),
    ("SB-5's evidence lacks why db was not read", one(C, '            evidence["db_not_read"] = mb.db_unread\n', "            pass\n")),
]
# Left out as equivalent: each would be caught by a second rule that the script keeps, so no test can tell it apart.
#   "an empty update is taken" ([[ ${#files[@]} -gt 1 ...): bootupd's state must name at least one path, and an empty update brings none.
#   "a file missing from the partition is taken" ([[ -n ${have[$key]+x} ]]): cmp and sha512sum of a file that is not there fail.
#   "a GRUB the state does not track is replaced" ([[ -n ${recorded[$key]+x} ]]): an empty record never equals "sha512:<hex>".
# The drop-in's name decides its place among the base's drop-ins: the fault renames it so that it sorts after migrate-static-grub-config.conf.
RENAME = "the drop-in sorts after the base's migration"
TESTS = ["tests/test_boot_loader_update.py"]
ONLY = sys.argv[2:]
FAULTS = [f for f in FAULTS if not ONLY or any(w in f[0] for w in ONLY)]
caught = 0
for name, edits in FAULTS:
    originals, renamed = {}, None
    try:
        if name == RENAME:
            src = ROOT / D
            renamed = (src, src.with_name("90-tgos-update.conf"))
            src.rename(renamed[1])
            test_file = ROOT / TESTS[0]
            originals[test_file] = test_file.read_text()
            test_file.write_text(originals[test_file].replace("30-tgos-update.conf", "90-tgos-update.conf"))
        else:
            for rel, old, new in edits:
                path = ROOT / rel
                text = originals.setdefault(path, path.read_text()) if path not in originals else path.read_text()
                assert text.count(old) == 1, f"{name}: the text to change must occur once in {rel}"
                path.write_text(text.replace(old, new, 1))
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-x", *TESTS],
                           cwd=ROOT, env={"PYTHONPATH": "src", "PYTHONDONTWRITEBYTECODE": "1", "PATH": "/usr/bin:/bin"},
                           capture_output=True, text=True)
    finally:
        for path, text in originals.items():
            path.write_text(text)
        if renamed:
            renamed[1].rename(renamed[0])
    ok = r.returncode != 0
    caught += ok
    first = [line for line in r.stdout.splitlines() if line.startswith(("FAILED", "ERROR"))][:1]
    print(f"{'CAUGHT' if ok else 'MISSED'}: {name}  {first[0][:140] if first else ''}", flush=True)
print(f"{caught}/{len(FAULTS)} planted faults caught")
