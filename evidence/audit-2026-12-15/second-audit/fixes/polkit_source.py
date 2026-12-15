#!/usr/bin/python3 -I
"""E-152, U-1: the facts about polkit and rpm-ostree that TGOS's rule 49-tgos-rpm-ostree.rules relies on, read in their source at the
versions in the 0.1.8 base (polkit 127, rpm-ostree 2026.3: evidence/M4/0.1.8/base/logs/compare/rpm-new-desktop.txt).

    python3 -I evidence/audit-2026-12-15/second-audit/fixes/polkit_source.py fetch DIR     download the files below into DIR
    python3 -I evidence/audit-2026-12-15/second-audit/fixes/polkit_source.py check DIR     print each fact with the line it rests on

The output of `check` is polkit-source.txt. It exits 1 if a fact does not hold. Reading a source is not running it: whether polkitd
and rpm-ostreed of the image behave so is shown only on a running system.
"""
import re
import sys
import urllib.request
from pathlib import Path

RAW = "https://raw.githubusercontent.com"
FILES = {
    "polkitbackendinteractiveauthority.c": f"{RAW}/polkit-org/polkit/127/src/polkitbackend/polkitbackendinteractiveauthority.c",
    "polkitbackendduktapeauthority.c": f"{RAW}/polkit-org/polkit/127/src/polkitbackend/polkitbackendduktapeauthority.c",
    "polkitbackendcommon.c": f"{RAW}/polkit-org/polkit/127/src/polkitbackend/polkitbackendcommon.c",
    "org.projectatomic.rpmostree1.policy": f"{RAW}/coreos/rpm-ostree/v2026.3/src/daemon/org.projectatomic.rpmostree1.policy",
    "rpmostreed-os.cxx": f"{RAW}/coreos/rpm-ostree/v2026.3/src/daemon/rpmostreed-os.cxx",
    "rpmostreed-sysroot.cxx": f"{RAW}/coreos/rpm-ostree/v2026.3/src/daemon/rpmostreed-sysroot.cxx",
    "rpmostreed-transaction.cxx": f"{RAW}/coreos/rpm-ostree/v2026.3/src/daemon/rpmostreed-transaction.cxx",
    "Makefile-daemon.am": f"{RAW}/coreos/rpm-ostree/v2026.3/Makefile-daemon.am",
}
P = r"org\.projectatomic\.rpmostree1\."
# (what it shows, file, a regular expression that must match in it)
FACTS = [
    ("polkitd: uid 0 is authorized for everything, before any rule is asked", "polkitbackendinteractiveauthority.c",
     r"special case: uid 0, root, is _always_ authorized for anything \*/\n\s+if \(!\(flags & POLKIT_CHECK_AUTHORIZATION_FLAGS_ALWAYS_CHECK\) && identity_is_root_user \(user_of_subject\)\)"),
    ("polkitd: rules come from /etc, /run, /usr/local/share and /usr/share", "polkitbackendduktapeauthority.c",
     r'rules_dirs\[0\] = g_strdup \(PACKAGE_SYSCONF_DIR "/polkit-1/rules\.d"\);\n\s+authority->priv->rules_dirs\[1\] = g_strdup \("/run/polkit-1/rules\.d"\);'),
    ("polkitd: only files that end in .rules", "polkitbackendduktapeauthority.c", r'g_str_has_suffix \(name, "\.rules"\)'),
    ("polkitd: the files of all folders are sorted together", "polkitbackendduktapeauthority.c",
     r"files = g_list_sort \(files, \(GCompareFunc\) polkit_backend_common_rules_file_name_cmp\);"),
    ("polkitd: ... by their name (strcmp), and for one name /etc before /usr", "polkitbackendcommon.c",
     r"ret = g_strcmp0 \(a_base, b_base\);\n\s+if \(ret == 0\)\n\s+\{\n\s+/\* /etc wins over /usr \*/"),
    ("rpm-ostree: no rules file of its own (only the .policy file is installed)", "Makefile-daemon.am",
     r"polkit_policy_DATA = \$\(srcdir\)/src/daemon/org\.projectatomic\.rpmostree1\.policy"),
    ("rpm-ostree's default for rollback: an administrator's password, kept in an active session", "org.projectatomic.rpmostree1.policy",
     r'<action id="' + P + r'rollback">(?:(?!</action>).)*<allow_any>auth_admin</allow_any>\s*<allow_inactive>auth_admin</allow_inactive>\s*<allow_active>auth_admin_keep</allow_active>'),
    ("rpm-ostree's default for cleanup: the same", "org.projectatomic.rpmostree1.policy",
     r'<action id="' + P + r'cleanup">(?:(?!</action>).)*<allow_any>auth_admin</allow_any>\s*<allow_inactive>auth_admin</allow_inactive>\s*<allow_active>auth_admin_keep</allow_active>'),
    ("rpm-ostree's default for cancel: the same", "org.projectatomic.rpmostree1.policy",
     r'<action id="' + P + r'cancel">(?:(?!</action>).)*<allow_any>auth_admin</allow_any>\s*<allow_inactive>auth_admin</allow_inactive>\s*<allow_active>auth_admin_keep</allow_active>'),
    ("rpm-ostree's default for install-uninstall-packages: the same", "org.projectatomic.rpmostree1.policy",
     r'<action id="' + P + r'install-uninstall-packages">(?:(?!</action>).)*<allow_any>auth_admin</allow_any>\s*<allow_inactive>auth_admin</allow_inactive>\s*<allow_active>auth_admin_keep</allow_active>'),
    ("rpm-ostree's default for client-management: yes in an active session", "org.projectatomic.rpmostree1.policy",
     r'<action id="' + P + r'client-management">(?:(?!</action>).)*<allow_active>yes</allow_active>'),
    ("rpmostreed: a caller with uid 0 is authorized without polkit", "rpmostreed-sysroot.cxx", r"\*out_authorized = \(uid == 0\);"),
    ("rpmostreed: ... and that is asked first for the OS interface's methods", "rpmostreed-os.cxx",
     r"if \(!rpmostreed_sysroot_authorize_direct \(sysroot, invocation, &authorized, &local_error\)\)"),
    ("rpmostreed: Rollback and ClearRollbackTarget need rollback", "rpmostreed-os.cxx",
     r'g_strcmp0 \(method_name, "Rollback"\) == 0\n\s+\|\| g_strcmp0 \(method_name, "ClearRollbackTarget"\) == 0\)\n\s+\{\n\s+g_ptr_array_add \(actions, \(void \*\)"' + P + r'rollback"\);'),
    ("rpmostreed: Cleanup needs cleanup", "rpmostreed-os.cxx",
     r'g_strcmp0 \(method_name, "Cleanup"\) == 0\)\n\s+\{\n\s+g_ptr_array_add \(actions, \(void \*\)"' + P + r'cleanup"\);'),
    ("rpmostreed: PkgChange needs install-uninstall-packages", "rpmostreed-os.cxx",
     r'g_strcmp0 \(method_name, "PkgChange"\) == 0\)\n\s+\{\n\s+g_ptr_array_add \(actions, \(void \*\)"' + P + r'install-uninstall-packages"\);'),
    ("rpmostreed: Upgrade and AutomaticUpdateTrigger need upgrade", "rpmostreed-os.cxx",
     r'g_strcmp0 \(method_name, "Upgrade"\) == 0\n\s+\|\| g_strcmp0 \(method_name, "AutomaticUpdateTrigger"\) == 0\)\n\s+\{\n\s+g_ptr_array_add \(actions, \(void \*\)"' + P + r'upgrade"\);'),
    ("rpmostreed: Deploy needs deploy", "rpmostreed-os.cxx",
     r'"Deploy"\) == 0\)\n\s+\{\n\s+g_ptr_array_add \(actions, \(void \*\)"' + P + r'deploy"\);'),
    ("rpmostreed: kernel arguments and the initramfs need bootconfig", "rpmostreed-os.cxx",
     r'"KernelArgs"\) == 0\n\s+\|\| g_strcmp0 \(method_name, "InitramfsEtc"\) == 0\)\n\s+\{\n\s+g_ptr_array_add \(actions, \(void \*\)"' + P + r'bootconfig"\);'),
    ("rpmostreed: UpdateDeployment with packages needs install-uninstall-packages", "rpmostreed-os.cxx",
     r'\|\| no_layering\)\n\s+g_ptr_array_add \(actions,\n\s+\(void \*\)"' + P + r'install-uninstall-packages"\);'),
    ("rpmostreed: the Sysroot's Cancel needs cancel", "rpmostreed-sysroot.cxx",
     r'g_strcmp0 \(method_name, "Cancel"\) == 0\)\n\s+\{\n\s+action = "' + P + r'cancel";'),
    ("rpmostreed: RegisterClient is allowed for a user with an active session, and never asks interactively", "rpmostreed-sysroot.cxx",
     r'// We never do interactive auth for these\n\s+allow_interactive_auth = false;\n\s+action = "' + P + r'client-management";'),
    ("rpmostreed: GetOS and Reload are always allowed", "rpmostreed-sysroot.cxx", r'GetOS\(\) and Reload\(\) are always allowed'),
    ("rpmostreed: only root or the user who started a transaction may connect to it (and cancel it there)", "rpmostreed-transaction.cxx",
     r"if \(peer_uid != 0 && peer_uid != priv->initiating_uid\)"),
]


def fetch(d: Path) -> None:
    d.mkdir(parents=True, exist_ok=True)
    for name, url in FILES.items():
        with urllib.request.urlopen(url, timeout=60) as r:
            (d / name).write_bytes(r.read())
        print("fetched", url)


def check(d: Path) -> int:
    bad = 0
    print("# polkit 127 and rpm-ostree 2026.3, raw.githubusercontent.com at those tags, read by polkit_source.py.")
    for name, url in FILES.items():
        print(f"# {name}: {url}")
    for what, name, pattern in FACTS:
        text = (d / name).read_text(errors="replace")
        m = re.search(pattern, text, re.S if "(?:(?!" in pattern else 0)
        if m:
            line = text.count("\n", 0, m.start()) + 1
            first = text[m.start():].split("\n", 1)[0].strip()
            print(f"holds: {what}\n    {name}:{line}: {first[:150]}")
        else:
            bad += 1
            print(f"DOES NOT HOLD: {what} ({name})")
    print(f"{len(FACTS) - bad} of {len(FACTS)} facts hold")
    return 1 if bad else 0


if __name__ == "__main__":
    cmd, where = sys.argv[1], Path(sys.argv[2])
    sys.exit(fetch(where) if cmd == "fetch" else check(where))
