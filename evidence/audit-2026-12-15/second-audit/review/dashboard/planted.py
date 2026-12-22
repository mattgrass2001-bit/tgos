"""Reviewer's planted faults for local/fix-dash 0b66039, applied to a COPY of the worktree (argv[1]), one at a time, then taken back.

    python3 -I evidence/audit-2026-12-15/second-audit/review/dashboard/planted.py REPO_COPY
"""
import os
import subprocess
import tempfile
import sys
from pathlib import Path

ROOT = Path(sys.argv[1])
TESTS = ["tests/test_audit2_dashboard.py", "tests/test_dashboard_packaging.py", "tests/test_dashboard_helper.py",
         "tests/test_dashboard_model.py", "tests/test_honest_machines.py"]
TRIGGER = "packaging/dashboard/tgos-dashboard-trigger"
POLICY = "packaging/dashboard/org.tgos.dashboard.policy"
INSTALL = "packaging/dashboard/install.sh"
SOURCES = "src/tgos/dashboard/sources.py"
MODEL = "src/tgos/dashboard/model.py"
ACTIONS = "src/tgos/dashboard/actions.py"
APP = "src/tgos/dashboard/app.py"
NEWRULE = "image/files/usr/share/polkit-1/rules.d/49-wheel-units.rules"

FAULTS = [
    ("trigger-strips-whitespace", "trigger accepts 'status ' / 'status\\n' (argv[0].strip())",
     [(TRIGGER, "argv[0] not in UNITS:", "argv[0].strip() not in UNITS:"),
      (TRIGGER, "UNITS[argv[0]]]", "UNITS[argv[0].strip()]]")]),
    ("trigger-passes-tail-before-unit", "trigger passes argv[1:] to systemctl, before the unit",
     [(TRIGGER, "if len(argv) != 1 or argv[0] not in UNITS:", "if not argv or argv[0] not in UNITS:"),
      (TRIGGER, 'return [SYSTEMCTL, "start", "--job-mode=fail", UNITS[argv[0]]]',
       'return [SYSTEMCTL, "start", "--job-mode=fail", *argv[1:], UNITS[argv[0]]]')]),
    ("trigger-restart-verb", "trigger uses `restart` instead of `start`",
     [(TRIGGER, '[SYSTEMCTL, "start",', '[SYSTEMCTL, "restart",')]),
    ("trigger-no-block", "trigger adds --no-block (dashboard reloads before the job ran)",
     [(TRIGGER, '"--job-mode=fail", UNITS', '"--job-mode=fail", "--no-block", UNITS')]),
    ("trigger-replace-irreversibly", "trigger job mode replace-irreversibly",
     [(TRIGGER, '"--job-mode=fail"', '"--job-mode=replace-irreversibly"')]),
    ("trigger-no-isolation", "trigger shebang without -I",
     [(TRIGGER, "#!@PYTHON@ -I", "#!@PYTHON@")]),
    ("trigger-case-insensitive", "trigger accepts any case (argv[0].lower())",
     [(TRIGGER, "argv[0] not in UNITS:", "argv[0].lower() not in UNITS:"),
      (TRIGGER, "UNITS[argv[0]]]", "UNITS[argv[0].lower()]]")]),
    ("policy-active-auth-keep", "trigger action allow_active auth_admin_keep",
     [(POLICY, "<allow_active>yes</allow_active>", "<allow_active>auth_admin_keep</allow_active>")]),
    ("policy-exec-path-typo", "trigger action exec.path typo",
     [(POLICY, "@LIBEXECDIR@/tgos/tgos-dashboard-trigger</annotate>", "@LIBEXECDIR@/tgos/tgos-dashboard-triger</annotate>")]),
    ("policy-any-auth-self", "trigger action allow_any auth_self (remote users with their own password)",
     [(POLICY, "<allow_any>no</allow_any>", "<allow_any>auth_self</allow_any>")]),
    ("policy-cmdline-short", "run-tgos message uses $(cmdline_short) (truncated in the middle above 80 chars)",
     [(POLICY, "administrator: $(command_line)</message>", "administrator: $(cmdline_short)</message>")]),
    ("rule-wheel-manage-units", "a new image rule grants manage-units to wheel members (no unit named)",
     [(NEWRULE, None, 'polkit.addRule(function(action, subject) {\n'
                      '    if (action.id == "org.freedesktop.systemd1.manage-units" && subject.isInGroup("wheel"))\n'
                      '        return polkit.Result.YES;\n});\n')]),
    ("rule-prefix-match", "a new image rule grants manage-units for any unit starting with tgos-",
     [(NEWRULE, None, 'polkit.addRule(function(action, subject) {\n'
                      '    var u = action.lookup("unit") || "";\n'
                      '    if (action.id == "org.freedesktop.systemd1.manage-units" && u.indexOf("tgos-") == 0 &&\n'
                      '        subject.local && subject.active) return polkit.Result.YES;\n});\n')]),
    ("install-rule-into-etc", "install.sh writes the old rule into /etc/polkit-1/rules.d",
     [(INSTALL, 'subst "$HERE/org.tgos.dashboard.policy"',
       'mkdir -p "$DESTDIR/etc/polkit-1/rules.d"; printf \'%s\\n\' \'polkit.addRule(function(action, subject) { if (action.id == "org.freedesktop.systemd1.manage-units" && subject.local && subject.active && (action.lookup("unit") == "tgos-status.service")) return polkit.Result.YES; });\' > "$DESTDIR/etc/polkit-1/rules.d/50-x.rules"\n'
       'subst "$HERE/org.tgos.dashboard.policy"')]),
    ("untrusted-only-when-both", "untrusted only when both options are given",
     [(SOURCES, "inp.attestation_untrusted = \" and \".join(",
       "inp.attestation_untrusted = \"\" if not (attestation_file and attestation_conf) else \" and \".join(")]),
    ("untrusted-notice-dropped", "no error notice for the untrusted options",
     [(MODEL, "    if inp.attestation_untrusted:\n        notices.append(", "    if False:\n        notices.append(")]),
    ("untrusted-mode-switches-on", "only Run attestation off; mode switches stay on",
     [(MODEL, 'ActionState("mode_protected", "Restart into Protected Gaming Mode", False, why),\n                       '
              'ActionState("mode_general", "Restart into General (developer) mode", False, why)]',
       'ActionState("mode_protected", "Restart into Protected Gaming Mode", True, why),\n                       '
       'ActionState("mode_general", "Restart into General (developer) mode", True, why)]')]),
    ("bare-pkexec-mode-fallback", "bare 'pkexec' only in the mode fallback",
     [(ACTIONS, 'return [PKEXEC, tgos, "mode", target, "--reboot"]', 'return ["pkexec", tgos, "mode", target, "--reboot"]')]),
    ("startable-without-trigger", "unit_startable ignores whether the trigger is installed",
     [(ACTIONS, 'return unit_installed(name) and Path(TRIGGER).is_file() and os.access(TRIGGER, os.X_OK)',
       'return unit_installed(name)')]),
    ("tgos-cwd-relative", "tgos_command falls back to a relative 'tgos'",
     [(SOURCES, "if os.path.isfile(p) and os.access(p, os.X_OK)), TGOS_BINARIES[0])",
       "if os.path.isfile(p) and os.access(p, os.X_OK)), \"tgos\")")]),
    ("trigger-denied-message-generic", "pkexec 127 for the trigger explained generically",
     [(ACTIONS, "    if res.returncode == 127 and _is_trigger(res):", "    if False:")]),
    ("pkexec-path-local", "PKEXEC = /usr/local/bin/pkexec",
     [(ACTIONS, 'PKEXEC = "/usr/bin/pkexec"', 'PKEXEC = "/usr/local/bin/pkexec"')]),
]


def run() -> tuple[int, str]:
    p = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *TESTS], cwd=ROOT,
                       capture_output=True, text=True, env={"PYTHONPATH": "src", "PATH": os.environ["PATH"],
                                                            "HOME": tempfile.gettempdir()}, timeout=600)
    return p.returncode, (p.stdout.strip().splitlines() or ["?"])[-1]


def main() -> int:
    rc, line = run()
    print(f"baseline: exit {rc}: {line}")
    caught = 0
    for name, what, edits in FAULTS:
        saved = {}
        try:
            for f, old, new in edits:
                path = ROOT / f
                if old is None:
                    saved.setdefault(f, None if not path.exists() else path.read_text())
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text(new)
                    continue
                text = path.read_text()
                saved.setdefault(f, text)
                assert text.count(old) == 1, (name, f, old, text.count(old))
                path.write_text(text.replace(old, new))
            rc, line = run()
            ok = rc != 0
            caught += ok
            print(f"{'CAUGHT ' if ok else 'MISSED '} {name}: {what} -> {line}")
        finally:
            for f, text in saved.items():
                if text is None:
                    (ROOT / f).unlink()
                else:
                    (ROOT / f).write_text(text)
    rc, line = run()
    print(f"{caught} of {len(FAULTS)} caught; after restoring: exit {rc}: {line}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
