#!/usr/bin/python3 -I
"""E-152, the review's RU-1: the facts about the update path that decide which of rpm-ostree's actions TGOS's polkit rule
(49-tgos-rpm-ostree.rules) must ask a password for, read in the source at the versions in the 0.1.8 base (rpm-ostree 2026.3, ostree
2026.4, bootc 1.17.1, uupd 1.5.10: evidence/M4/0.1.8/base/logs/compare/rpm-new-desktop.txt).

    python3 -I evidence/audit-2026-12-15/second-audit/fixes/update_path_source.py fetch DIR     download the files below into DIR
    python3 -I evidence/audit-2026-12-15/second-audit/fixes/update_path_source.py check DIR     print each fact with the line it rests on

The output of `check` is update-path-source.txt. It exits 1 if a fact does not hold. A fact marked "not:" holds when its expression
does NOT match. Reading a source is not running it: how rpm-ostreed, ostree, bootc and uupd of the image behave together is shown only
on a running system (the record's lab checks).
"""
import re
import sys
import urllib.request
from pathlib import Path

RAW = "https://raw.githubusercontent.com"
RO, OS, BC, UU = (f"{RAW}/coreos/rpm-ostree/v2026.3", f"{RAW}/ostreedev/ostree/v2026.4", f"{RAW}/bootc-dev/bootc/v1.17.1",
                  f"{RAW}/ublue-os/uupd/v1.5.10")
FILES = {
    "rpmostreed-os.cxx": f"{RO}/src/daemon/rpmostreed-os.cxx",
    "rpmostreed-sysroot.cxx": f"{RO}/src/daemon/rpmostreed-sysroot.cxx",
    "rpmostreed-transaction-types.cxx": f"{RO}/src/daemon/rpmostreed-transaction-types.cxx",
    "rpmostree-sysroot-upgrader.cxx": f"{RO}/src/daemon/rpmostree-sysroot-upgrader.cxx",
    "rpmostree-sysroot-core.cxx": f"{RO}/src/daemon/rpmostree-sysroot-core.cxx",
    "rpmostree-builtin-upgrade.cxx": f"{RO}/src/app/rpmostree-builtin-upgrade.cxx",
    "ostree-sysroot.c": f"{OS}/src/libostree/ostree-sysroot.c",
    "ostree-sysroot-deploy.c": f"{OS}/src/libostree/ostree-sysroot-deploy.c",
    "bootc-cli.rs": f"{BC}/crates/lib/src/cli.rs",
    "bootc-deploy.rs": f"{BC}/crates/lib/src/deploy.rs",
    "ostree-ext-store.rs": f"{BC}/crates/ostree-ext/src/container/store.rs",
    "uupd-update.go": f"{UU}/cmd/update.go",
    "uupd-system.go": f"{UU}/drv/system/system.go",
    "uupd-rpmostree.go": f"{UU}/drv/rpmostree/rpmostree.go",
    "uupd-hardware.go": f"{UU}/checks/hardware.go",
}
P = r"org\.projectatomic\.rpmostree1\."
# (what it shows, file, a regular expression that must match in it; "not:" before the expression: it must not match)
FACTS = [
    # who is asked, and how
    ("rpmostreed asks polkit with user interaction allowed for every action of the OS interface: a program in the background of the "
     "session gets the password window too, as the command line does", "rpmostreed-os.cxx",
     r"polkit_authority_check_authorization_sync \(\s*authority, subject, action, NULL, POLKIT_CHECK_AUTHORIZATION_FLAGS_ALLOW_USER_INTERACTION,"),
    ("rpmostreed: Upgrade and AutomaticUpdateTrigger need upgrade", "rpmostreed-os.cxx",
     r'"Upgrade"\) == 0\n\s+\|\| g_strcmp0 \(method_name, "AutomaticUpdateTrigger"\) == 0\)\n\s+\{\n\s+g_ptr_array_add \(actions, \(void \*\)"' + P + r'upgrade"\);'),
    ("rpmostreed: the options of Upgrade are not looked at for the authorization (lock-finalization is not named in the file)",
     "rpmostreed-os.cxx", r"not:lock-finalization"),
    ("rpmostreed: the three downloads and RefreshMd need repo-refresh", "rpmostreed-os.cxx",
     r'"DownloadDeployRpmDiff"\) == 0(?:(?!g_ptr_array_add).)*"DownloadUpdateRpmDiff"\) == 0(?:(?!g_ptr_array_add).)*"DownloadRebaseRpmDiff"\) == 0'
     r'(?:(?!g_ptr_array_add).)*"RefreshMd"\) == 0\)\s+\{\s+g_ptr_array_add \(actions, \(void \*\)"' + P + r'repo-refresh"\);'),
    ("rpm-ostree upgrade --check and --preview call AutomaticUpdateTrigger (mode check), so they need upgrade", "rpmostree-builtin-upgrade.cxx",
     r'"mode", "s", check_or_preview \? "check" : "auto"\);(?:(?!\}\n  else).)*rpmostree_os_call_automatic_update_trigger_sync'),
    ("rpm-ostree upgrade --lock-finalization passes lock-finalization to Upgrade", "rpmostree-builtin-upgrade.cxx",
     r'g_variant_dict_insert \(&dict, "lock-finalization", "b", opt_lock_finalization\);'),
    # what the lock does
    ("rpmostreed: the upgrade transaction turns lock-finalization into the upgrader's flag", "rpmostreed-transaction-types.cxx",
     r'if \(deploy_has_bool_option \(self, "lock-finalization"\)\)\n\s+upgrader_flags \|= RPMOSTREE_SYSROOT_UPGRADER_FLAGS_LOCK_FINALIZATION;'),
    ("rpm-ostree: ... and stages the new deployment locked", "rpmostree-sysroot-upgrader.cxx",
     r"\.locked = \(self->flags & RPMOSTREE_SYSROOT_UPGRADER_FLAGS_LOCK_FINALIZATION\),"),
    ("ostree: a locked staged deployment is not finalized at shutdown", "ostree-sysroot-deploy.c",
     r'if \(locked\)\n\s+\{\n\s+ot_journal_print \(LOG_INFO, "Not finalizing; deployment is locked for finalization"\);\n\s+return TRUE;'),
    # the rpm-ostree path (a PC with local rpm-ostree changes): nothing unlocks it
    ("ostree lists the staged deployment first", "ostree-sysroot.c",
     r"/\* Staged shows up first \*/\n\s+if \(self->staged_deployment\)\n\s+g_ptr_array_insert \(deployments, 0, g_object_ref \(self->staged_deployment\)\);"),
    ("rpm-ostree upgrades from the first deployment of the OS (so from a staged one)", "rpmostree-sysroot-core.cxx",
     r"rpmostree_syscore_get_origin_merge_deployment \(OstreeSysroot \*self, const char \*osname\)\n\{\n\s+g_autoptr \(GPtrArray\) deployments = "
     r"ostree_sysroot_get_deployments \(self\);\n\n\s+for \(guint i = 0; i < deployments->len; i\+\+\)\n\s+\{(?:(?!\n\s+\}\n).)*return \(OstreeDeployment \*\)g_object_ref \(deployment\);"),
    ("rpm-ostree: the newest image counts as a change only if its commit differs from that deployment's", "rpmostree-sysroot-upgrader.cxx",
     r"gboolean changed = !g_str_equal \(new_base_rev, self->base_revision\);"),
    ("rpm-ostree: no change gives 'No upgrade available.' and writes no deployment, so the lock stays", "rpmostreed-transaction-types.cxx",
     r'else if \(is_upgrade\)\n\s+rpmostree_output_message \("No upgrade available\."\);\n\s+else\n\s+rpmostree_output_message \("No change\."\);\n\s+\}\n\n\s+return TRUE;'),
    ("uupd's update on the rpm-ostree path is a plain `rpm-ostree upgrade`", "uupd-rpmostree.go",
     r'cli := \[\]string\{binaryPath, "upgrade"\}'),
    # the bootc path: bootc unlocks
    ("uupd's update on the bootc path is `bootc upgrade --quiet --progress-fd 3`", "uupd-system.go",
     r'cli := \[\]string\{binaryPath, "upgrade", "--quiet", "--progress-fd", "3"\}'),
    ("bootc upgrade (not --check) unlocks a locked staged deployment of the same image", "bootc-cli.rs",
     r'\} else if !opts\.check \{\n\s+// --apply or no flags: clear download-only mode\n(?:\s+//[^\n]*\n)*\s+if staged\.is_finalization_locked\(\) \{\n\s+'
     r'storage\.get_ostree\(\)\?\.change_finalization\(&staged\)\?;\n\s+println!\("Staged deployment will now be applied on reboot"\);'),
    # repo-refresh and the review's claim about the bootc path
    ("uupd runs the system update also when its check found nothing", "uupd-update.go",
     r'if systemModuleEnabled && !force && !systemUpdateAvailable \{\n\s+slog\.Debug\("System update check reported no updates, running the system update to verify",'),
    ("uupd: ... the module runs whenever it is enabled, whatever the check said", "uupd-update.go",
     r"if mainSystemDriverConfig\.Enabled \{\n(?:\t\t[^\n]*\n){1,3}\t\t_ = runModule\(mainSystemDriverConfig\.Title, &tracker, &outputs, mainSystemDriver\.Update\)"),
    ("ostree-ext: an image is 'already present' when the stored manifest digest for its reference is the registry's", "ostree-ext-store.rs",
     r"if previous_state\.manifest_digest == manifest_digest \{\n\s+return Ok\(PrepareResult::AlreadyPresent\(previous_state\)\);"),
    ("bootc: an image already stored is pulled as 'No changes in ... => digest', without an error", "bootc-deploy.rs",
     r'PrepareResult::AlreadyPresent\(c\) => \{\n\s+println!\("No changes in \{imgref:#\} => \{\}", c\.manifest_digest\);\n\s+return Ok\(PreparedPullResult::AlreadyPresent'),
    ("bootc upgrade: ... and staged when it is neither the staged nor the booted image", "bootc-cli.rs",
     r'\} else if booted_unchanged \{\n\s+println!\("No update available\."\)\n\s+\} else \{\n\s+let stateroot = booted_ostree\.stateroot\(\);\n\s+'
     r'let from = MergeState::from_stateroot\(storage, &stateroot\)\?;\n\s+crate::deploy::stage\('),
    # repo-refresh keeps the daemon busy
    ("rpmostreed refuses a new transaction while another one runs, for every caller", "rpmostreed-sysroot.cxx",
     r'if \(self->transaction\)\n\s+\{\n\s+if \(rpmostreed_transaction_is_compatible \(self->transaction, invocation\)\)(?:(?!\n\s+\}\n\s+\*out_compat_txn = NULL).)*'
     r'G_IO_ERROR_BUSY,\n\s+"Transaction in progress: %s'),
    ("rpmostreed: DownloadUpdateRpmDiff starts such a transaction", "rpmostreed-os.cxx",
     r"os_handle_download_update_rpm_diff \(RPMOSTreeOS \*interface, GDBusMethodInvocation \*invocation\)\n\{(?:(?!\n\}\n).)*"
     r"rpmostreed_sysroot_prep_for_txn(?:(?!\n\}\n).)*rpmostreed_transaction_new_package_diff"),
    ("rpmostreed: RefreshMd starts one too", "rpmostreed-os.cxx",
     r"os_handle_refresh_md \((?:(?!\n\}\n).)*rpmostreed_sysroot_prep_for_txn(?:(?!\n\}\n).)*rpmostreed_transaction_new_refresh_md"),
    # what no polkit rule closes: uupd's hardware checks
    ("uupd: a failed hardware check ends the run without an update (a metered network: no update, no error)", "uupd-update.go",
     r'err := checks\.RunHwChecks\(\)\n\s+if err != nil \{\n\s+if errors\.Is\(err, checks\.ErrMeteredNetwork\) \{\n\s+slog\.Info\("Skipping updates, network is metered"\)\n'
     r'\s+return nil\n\s+\}\n\s+slog\.Error\("Hardware checks failed", "error", err\)\n\s+return err'),
    ("uupd's hardware checks fail when the 5-minute load is above the limit", "uupd-hardware.go", r"if avg\.Load5 > float64\(max\) \{"),
    ("... when memory use is above the limit", "uupd-hardware.go", r"if v\.UsedPercent > float64\(max\) \{"),
    ("... when the network receives more than the limit", "uupd-hardware.go",
     r'return fmt\.Errorf\("network is busy, with above %d bytes received \(%v\)", max, netAvg\)'),
]


def fetch(target: Path) -> None:
    target.mkdir(parents=True, exist_ok=True)
    for name, url in FILES.items():
        with urllib.request.urlopen(url, timeout=60) as r:
            (target / name).write_bytes(r.read())
        print(f"fetched {name} from {url}")


def check(src: Path) -> int:
    held = 0
    for what, name, expr in FACTS:
        text = (src / name).read_text()
        negative = expr.startswith("not:")
        m = re.search(expr[4:] if negative else expr, text, re.S)
        ok = (m is None) if negative else (m is not None)
        held += ok
        print(f"{'holds' if ok else 'DOES NOT HOLD'}: {what}")
        if m is not None:
            line = text.count("\n", 0, m.start()) + 1
            print(f"    {name}:{line}: {text.splitlines()[line - 1].strip()}")
        elif negative:
            print(f"    {name}: no match for {expr[4:]!r}")
    print(f"{held} of {len(FACTS)} facts hold")
    return 0 if held == len(FACTS) else 1


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] not in ("fetch", "check"):
        sys.exit(__doc__)
    if sys.argv[1] == "fetch":
        fetch(Path(sys.argv[2]))
        sys.exit(0)
    sys.exit(check(Path(sys.argv[2])))
