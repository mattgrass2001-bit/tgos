"""Planted faults, round 2 of the dashboard fix (E-153, review RD-1 to RD-4, TG-1, TG-2): the 19 faults of round 1, the 22 of the
independent reviewer (2 of which round 1 missed) and new ones for this round. Each is one change to the fixed code, applied to the
checkout, tested, and taken back.

    python3 -I evidence/audit-2026-12-15/second-audit/fixes/dashboard/planted_faults_round2.py REPO

Run from a clean checkout of the fix: the script restores every file it changed, also when a test run fails or stops. Texts that
round 2 changed (the trigger's argument list, the model's untrusted test) are mapped to their new form (FIXUPS); a fault that is
equivalent to the code (it changes no behaviour) is listed with EQUIVALENT and is not counted.
"""
import importlib.util
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = Path(sys.argv[1]).resolve()


def load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


round1 = load(HERE / "planted_faults.py", "round1")
reviewer = load(HERE.parent.parent / "review" / "dashboard" / "planted.py", "reviewer")      # reads REPO from sys.argv[1]

TESTS = ["tests/test_audit2_dashboard.py", "tests/test_dashboard_packaging.py", "tests/test_dashboard_helper.py",
         "tests/test_dashboard_model.py", "tests/test_dashboard_strict.py", "tests/test_honest_machines.py",
         "tests/test_protocol_hardening.py", "tests/test_round4_protocol.py", "tests/test_games_profile.py",
         "tests/test_audit2_local.py"]

# Text of the code before round 2 -> after (in the `old` and `new` parts of the older faults).
FIXUPS = [
    ('[SYSTEMCTL, "start",', '[SYSTEMCTL, "--no-ask-password", "start",'),
    ('    if inp.attestation_untrusted:     # KI-98: a result', '    if untrusted:     # KI-98, RD-1: a result'),
    ("    if inp.attestation_untrusted:\n        notices.append(", "    if untrusted_attestation(inp):\n        notices.append("),
    ("    if False:\n        notices.append(", "    if False:\n        notices.append("),
]
TRIGGER = "packaging/dashboard/tgos-dashboard-trigger"
SOURCES = "src/tgos/dashboard/sources.py"
MODEL = "src/tgos/dashboard/model.py"
MAIN = "src/tgos/dashboard/__main__.py"
HELPER = "src/tgos/dashboard/helper.py"
TESTFILE = "tests/test_audit2_dashboard.py"

OLD_PARSER = '''    import re
    from urllib.parse import urlparse
    cfg = AttestationConfig(path=path, present=True)
    for n, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        m = re.match(r"^(?:export\\s+)?([A-Za-z_][A-Za-z0-9_]*)\\s*=\\s*(.*)$", line)
        if not m:
            cfg.problems.append(f"{path}:{n}: not a KEY=VALUE line")
            continue
        key, value = m.group(1).upper(), m.group(2).strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\\"":
            value = value[1:-1]
        if key == "VERIFIER_URL":
            u = urlparse(value)
            if u.scheme not in ("http", "https") or not u.netloc:
                cfg.problems.append(f"{path}:{n}: VERIFIER_URL must be an http(s) URL")
            else:
                cfg.verifier_url = value
        elif key == "VERIFIER_PUBLIC_KEY":
            cfg.verifier_public_key = value or None
        elif key == "ALLOW_INSECURE_HTTP":
            cfg.allow_insecure_http = value.lower() in ("1", "yes", "true", "on")
    return cfg
'''

NEW = [
    ("rd1-status-file-not-untrusted", "--status-file does not make the embedded result untrusted",
     [(MODEL, '{"file": "--status-file", "testing": "--testing-env-run-dir"}', '{"testing": "--testing-env-run-dir"}')]),
    ("rd1-testing-run-dir-not-untrusted", "--testing-env-run-dir does not make the embedded result untrusted",
     [(MODEL, '{"file": "--status-file", "testing": "--testing-env-run-dir"}', '{"file": "--status-file"}')]),
    ("rd1-flag-missing-in-attestation", "build_attestation looks only at the two attestation options (round 1)",
     [(MODEL, "    untrusted = untrusted_attestation(inp)\n", "    untrusted = inp.attestation_untrusted\n")]),
    ("rd1-notice-only-for-attestation-options", "no notice for the two status sources",
     [(MODEL, "    if untrusted_attestation(inp):\n        notices.append(", "    if inp.attestation_untrusted:\n        notices.append(")]),
    ("rd1-source-name-in-notice-lost", "the helper returns only the attestation options, never the status sources",
     [(MODEL, '    own = {"file": "--status-file", "testing": "--testing-env-run-dir"}.get(inp.status_source, "")\n',
       '    own = ""\n')]),
    ("rd2-now-unmarked", "--now is accepted with root's own files",
     [(MAIN, "if args.now is not None and not (args.status_file or args.testing_env_run_dir):", "if False:")]),
    ("rd2-now-with-screenshot", "--now also accepted with --screenshot (renders root's own files)",
     [(MAIN, "not (args.status_file or args.testing_env_run_dir):", "not (args.status_file or args.testing_env_run_dir or args.screenshot):")]),
    ("rd2-now-with-attestation-file", "--now also accepted with --attestation-file",
     [(MAIN, "not (args.status_file or args.testing_env_run_dir):", "not (args.status_file or args.testing_env_run_dir or args.attestation_file):")]),
    ("rd2-now-with-games", "--now also accepted with --games",
     [(MAIN, "not (args.status_file or args.testing_env_run_dir):", "not (args.status_file or args.testing_env_run_dir or args.games):")]),
    ("rd3-no-ask-password-dropped", "the trigger runs systemctl without --no-ask-password",
     [(TRIGGER, '[SYSTEMCTL, "--no-ask-password", "start",', '[SYSTEMCTL, "start",')]),
    ("rd3-no-ask-password-after-unit", "--no-ask-password is the last argument (systemctl reads it too: EQUIVALENT for systemctl)",
     [(TRIGGER, '[SYSTEMCTL, "--no-ask-password", "start", "--job-mode=fail", UNITS[argv[0]]]',
       '[SYSTEMCTL, "start", "--job-mode=fail", UNITS[argv[0]], "--no-ask-password"]')]),
    ("rd4-games-env-unmarked", "$TGOS_GAMES_FILE is not marked",
     [(SOURCES, '("$TGOS_GAMES_FILE" if os.environ.get("TGOS_GAMES_FILE") else "")', '""')]),
    ("rd4-games-option-unmarked", "--games is not marked",
     [(SOURCES, 'inp.games_untrusted = "--games" if games_file else', 'inp.games_untrusted = "" if games_file else')]),
    ("rd4-games-notice-dropped", "no notice for a game list the user chose",
     [(MODEL, "    if inp.games_untrusted and inp.games is not None:", "    if False:")]),
    ("rd4-games-message-unmarked", "the Games page's heading does not say the list is the user's",
     [(MODEL, "    if inp.games_untrusted:\n        msg +=", "    if False:\n        msg +=")]),
    ("rd4-images-list-marked", "the image's own list is marked as untrusted (breaks the normal flow)",
     [(SOURCES, 'inp.games_untrusted = "--games" if games_file else', 'inp.games_untrusted = "--games" if True else')]),
    ("ki105-sources-old-parser", "sources.py reads attestation.conf with its own (old) parser again",
     [(SOURCES, "    return _config(attestconf.parse(text, path))\n", OLD_PARSER)]),
    ("ki105-load-not-failsafe", "an unreadable attestation.conf is read as absent (no problem shown)",
     [(SOURCES, "    return _config(attestconf.load(path))\n",
       "    c = attestconf.load(path)\n    return _config(c) if not c.problems else AttestationConfig(path=str(path), present=False)\n")]),
    ("ki102-helper-unbounded", "the helper reads a refusal without a bound",
     [(HELPER, "exc.read(MAX_ERROR_BODY)", "exc.read()")]),
    ("ki102-helper-limit-differs", "the helper's body limit differs from the agent's",
     [(HELPER, "MAX_ERROR_BODY = 64 * 1024  #", "MAX_ERROR_BODY = 1024 * 1024  #")]),
    ("ki102-helper-reason-uncut", "the helper keeps 1000 characters of a refusal, the agent 300",
     [(HELPER, "MAX_REASON = 300 ", "MAX_REASON = 1000")]),
]


def fix(text: str) -> str:
    for old, new in FIXUPS:
        text = text.replace(old, new)
    return text


def faults():
    out, seen = [], set()
    for src, label in ((round1.FAULTS, "round 1"), (reviewer.FAULTS, "reviewer")):
        for name, what, edits in src:
            key = ("r1-" if label == "round 1" else "rv-") + name
            out.append((key, f"[{label}] {what}", [(f, fix(o) if o is not None else None, fix(n)) for f, o, n in edits]))
    out += [(n, f"[round 2] {w}", e) for n, w, e in NEW]
    return out


def run_tests() -> tuple[int, str]:
    env = dict(os.environ, PYTHONPATH=str(REPO / "src"))
    out = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *TESTS], cwd=REPO, capture_output=True,
                         text=True, env=env, timeout=900)
    return out.returncode, (out.stdout.strip().splitlines() or ["?"])[-1]


def main() -> int:
    rc, last = run_tests()
    print(f"baseline (no fault): exit {rc}: {last}")
    if rc != 0:
        return 1
    caught = missed = equivalent = 0
    todo = faults()
    for name, what, changes in todo:
        saved: dict[Path, str | None] = {}
        try:
            for rel, old, new in changes:
                p = REPO / rel
                if p not in saved:
                    saved[p] = p.read_text() if p.exists() else None
                if old is None:
                    p.parent.mkdir(parents=True, exist_ok=True)
                    p.write_text(new)
                    continue
                text = p.read_text()
                assert text.count(old) == 1, (name, rel, old, text.count(old))
                p.write_text(text.replace(old, new))
            rc, last = run_tests()
        finally:
            for p, text in saved.items():
                if text is None:
                    p.unlink(missing_ok=True)
                else:
                    p.write_text(text)
        if rc != 0:
            caught += 1
            print(f"CAUGHT     {name}: {what} -> {last}")
        elif "EQUIVALENT" in what:
            equivalent += 1
            print(f"EQUIVALENT {name}: {what} -> {last}")
        else:
            missed += 1
            print(f"MISSED     {name}: {what} -> {last}")
    print(f"{caught} caught, {equivalent} equivalent (no behaviour change, not counted), {missed} missed, of {len(todo)} planted faults")
    rc, last = run_tests()
    print(f"after restoring: exit {rc}: {last}")
    return 0 if missed == 0 and rc == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
