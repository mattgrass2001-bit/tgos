"""Second audit, the dashboard's privilege boundary (KI-95, KI-98, KI-99; E-153; D-073, D-074).

The auditor's proof tests (evidence/audit-2026-12-15/second-audit/proof-tests/helper/) ported, and tests of the fix.

H-1 (KI-95): no polkit rule may say yes to systemd's `manage-units` for the dashboard's units. systemd gives polkit only the
    unit and the verb, never the job mode, so such a yes also lets the user run `systemctl start --job-mode=flush ...`, which
    cancels every queued job of the system. The dashboard now starts the units through
    `pkexec /usr/libexec/tgos/tgos-dashboard-trigger status|attest` (polkit action `org.tgos.dashboard.trigger`: yes for the
    active local session, no for everybody else), which accepts exactly one word and runs
    `/usr/bin/systemctl start --job-mode=fail UNIT` itself (it never reverses a job that is already queued).
H-2 (KI-98): a result or a verifier key from `--attestation-file` or `--attestation-conf` (files the user chose) is shown as
    untrusted and never used; Run attestation and the mode switches are off.
H-3 (KI-99): the pkexec dialog for `tgos` shows the command line, and the dashboard runs pkexec, the trigger, the mode helper and
    tgos by absolute paths, never through PATH.

All UNIT level: no polkitd and no systemd PID 1 ran. The rules are evaluated by node with a stand-in `polkit` object when node is
installed (otherwise their text is read).
"""
from __future__ import annotations

import base64
import copy
import importlib.machinery
import importlib.util
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from tgos.dashboard import actions, sources
from tgos.dashboard.actions import CommandResult
from tgos.dashboard.model import build_model
from tgos.verifier.service import RESULT_TTL, canonical

REPO = Path(__file__).resolve().parents[1]
PKG = REPO / "packaging" / "dashboard"
FIX = REPO / "tests" / "fixtures"

MANAGE = "org.freedesktop.systemd1.manage-units"
UNITS = ("tgos-status.service", "tgos-attest.service")
PKEXEC = "/usr/bin/pkexec"
TRIGGER = "/usr/libexec/tgos/tgos-dashboard-trigger"
TGOS = "/usr/bin/tgos"


@pytest.fixture(scope="module")
def dest(tmp_path_factory):
    """packaging/dashboard/install.sh run into an empty DESTDIR, as the image build runs it (TGOS_BIN=/usr/bin/tgos)."""
    if shutil.which("bash") is None:
        pytest.skip("bash not available")
    d = tmp_path_factory.mktemp("destdir")
    env = dict(os.environ, TGOS_PYTHONPATH=str(REPO / "src"), TGOS_BIN=TGOS, PYTHON=sys.executable)
    out = subprocess.run(["bash", str(PKG / "install.sh"), str(d)], capture_output=True, text=True, env=env, timeout=60)
    assert out.returncode == 0, out.stderr
    return d


# --- H-1: the job mode ---------------------------------------------------------------------------------------------------------
# The auditor's polkit_harness.js: polkit .rules files evaluated with a stand-in `polkit` object (no polkitd).
HARNESS = r"""
const fs = require("fs");
const [rulesFile, casesJson] = process.argv.slice(2);
const rules = [];
const polkit = {
  Result: { YES: "yes", NO: "no", AUTH_SELF: "auth_self", AUTH_SELF_KEEP: "auth_self_keep",
            AUTH_ADMIN: "auth_admin", AUTH_ADMIN_KEEP: "auth_admin_keep", NOT_HANDLED: null },
  addRule: (f) => rules.push(f),
  addAdminRule: () => {},
  log: () => {},
  spawn: () => { throw new Error("spawn not allowed in harness"); },
};
new Function("polkit", fs.readFileSync(rulesFile, "utf8"))(polkit);
const out = JSON.parse(casesJson).map((c) => {
  const action = { id: c.action, lookup: (k) => (c.details || {})[k] };
  const s = c.subject || {};
  const subject = { local: !!s.local, active: !!s.active, user: s.user || "u", pid: 1234, session: "1",
                    system_unit: s.system_unit, isInGroup: (g) => (s.groups || []).includes(g), isInNetGroup: () => false };
  for (const r of rules) { const v = r(action, subject); if (v !== undefined && v !== null) return v; }
  return null;
});
process.stdout.write(JSON.stringify(out));
"""

# The rule of 0.1.7 and earlier (packaging/dashboard/50-tgos-dashboard.rules until E-153): the control below shows that the
# harness sees its yes, so that the test of the shipped rules cannot pass because the harness answers nothing.
OLD_RULE = """polkit.addRule(function(action, subject) {
    if (action.id == "org.freedesktop.systemd1.manage-units" &&
        subject.local && subject.active &&
        (action.lookup("unit") == "tgos-status.service" ||
         action.lookup("unit") == "tgos-attest.service") &&
        (action.lookup("verb") == "start" || action.lookup("verb") == "restart")) {
        return polkit.Result.YES;
    }
});
"""


def evaluate_rules(rules: Path, cases: list[dict], tmp_path: Path) -> list:
    node = shutil.which("node")
    if node is None:            # no node: read the rule's text instead (it must not return YES for manage-units)
        text = rules.read_text()
        grants = MANAGE in text and "polkit.Result.YES" in text       # no unit need be named: a rule for a group grants it too (TG-1)
        return ["yes" if grants else None for _ in cases]
    harness = tmp_path / "polkit_harness.js"
    harness.write_text(HARNESS)
    out = subprocess.run([node, str(harness), str(rules), json.dumps(cases)], capture_output=True, text=True, timeout=30)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def shipped_polkit_rules(dest: Path) -> list[Path]:
    """Every polkit rules file TGOS ships: in the repository and as install.sh installs the dashboard's."""
    files = [p for top in ("packaging", "image/files") for p in (REPO / top).rglob("*.rules")
             if "polkit.addRule" in p.read_text(errors="replace")]
    for d in ("usr/share/polkit-1/rules.d", "etc/polkit-1/rules.d"):
        files += sorted((dest / d).glob("*")) if (dest / d).is_dir() else []
    return files


def manage_units_cases() -> list[dict]:
    subjects = ({"local": True, "active": True, "user": "player"}, {"local": True, "active": False, "user": "player"},
                {"local": False, "active": True, "user": "player"},
                # TG-1: a rule for a group names no unit (a wheel member, in the active session or not)
                {"local": True, "active": True, "user": "player", "groups": ["wheel"]},
                {"local": True, "active": False, "user": "player", "groups": ["wheel"]})
    verbs = ("start", "restart", "try-restart", "reload-or-restart", "stop", "reload")
    return [{"action": MANAGE, "details": {"unit": u, "verb": v}, "subject": s} for u in UNITS for v in verbs for s in subjects]


def test_h1_the_harness_sees_the_old_rules_yes(tmp_path):
    """Control (passes on the old and the new code): the harness answers yes to the old rule for start and restart, which is the
    answer systemd also gets for `systemctl start --job-mode=flush tgos-status.service`, and nothing for stop or a remote user."""
    old = tmp_path / "50-tgos-dashboard.rules"
    old.write_text(OLD_RULE)
    cases = [{"action": MANAGE, "details": {"unit": "tgos-status.service", "verb": v},
              "subject": {"local": True, "active": a}} for v in ("start", "restart", "stop") for a in (True, False)]
    answers = evaluate_rules(old, cases, tmp_path)
    if shutil.which("node"):
        assert answers == ["yes", None, "yes", None, None, None]
    else:
        assert answers[0] == "yes"


def test_h1_no_rule_answers_for_manage_units_of_the_dashboards_units(dest, tmp_path):
    """The auditor's H-1, widened to every shipped rules file, every verb and three kinds of user."""
    cases = manage_units_cases()
    granted = []
    for rules in shipped_polkit_rules(dest):
        for c, answer in zip(cases, evaluate_rules(rules, cases, tmp_path)):
            if answer == "yes":
                granted.append(f"{rules.relative_to(dest) if dest in rules.parents else rules.relative_to(REPO)}: "
                               f"{c['details']['verb']} {c['details']['unit']} {c['subject']}")
    assert not granted, (f"YES to {MANAGE}; systemd gives polkit no job mode, so this also lets the user flush every queued "
                         f"job or make reboots fail (replace-irreversibly): {granted}")


def test_h1_install_puts_no_rule_for_the_dashboard(dest):
    assert not (dest / "usr/share/polkit-1/rules.d/50-tgos-dashboard.rules").exists()
    assert "50-tgos-dashboard.rules" not in (PKG / "install.sh").read_text()


def policy_actions(path: Path) -> dict[str, ET.Element]:
    return {a.get("id"): a for a in ET.parse(path).getroot().findall("action")}


def test_h1_the_trigger_is_yes_only_for_the_active_local_session_and_pinned_to_its_path(dest):
    acts = policy_actions(dest / "usr/share/polkit-1/actions/org.tgos.dashboard.policy")
    trig = acts.get("org.tgos.dashboard.trigger")
    assert trig is not None, f"no polkit action for the dashboard's trigger: {sorted(acts)}"
    defaults = {e.tag: (e.text or "").strip() for e in trig.find("defaults")}
    assert defaults == {"allow_any": "no", "allow_inactive": "no", "allow_active": "yes"}
    annot = {a.get("key"): (a.text or "").strip() for a in trig.findall("annotate")}
    assert annot == {"org.freedesktop.policykit.exec.path": TRIGGER}         # nothing implied, no other program
    assert getattr(actions, "TRIGGER", None) == TRIGGER                       # the path the dashboard runs


def test_h1_no_other_dashboard_action_is_granted_without_a_password():
    """INV-18: the trigger is the dashboard's only `yes`; everything else asks for an administrator."""
    for policy in PKG.glob("*.policy"):
        for aid, a in policy_actions(policy).items():
            for e in a.find("defaults"):
                answer = (e.text or "").strip()
                if aid == "org.tgos.dashboard.trigger" and e.tag == "allow_active":
                    assert answer == "yes", (policy.name, aid, e.tag)
                else:
                    assert answer in ("no", "auth_admin"), (policy.name, aid, e.tag, answer)


def load_trigger(dest: Path):
    path = dest / "usr/libexec/tgos/tgos-dashboard-trigger"
    assert path.is_file(), "install.sh installs no /usr/libexec/tgos/tgos-dashboard-trigger"
    loader = importlib.machinery.SourceFileLoader("tgos_dashboard_trigger", str(path))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


def test_h1_the_trigger_starts_exactly_the_two_units_with_the_job_mode_fail(dest, monkeypatch):
    trig = load_trigger(dest)
    calls = []
    monkeypatch.setattr(os, "execv", lambda path, argv: calls.append((path, list(argv))))
    for word, unit in (("status", "tgos-status.service"), ("attest", "tgos-attest.service")):
        calls.clear()
        trig.main([word])
        assert calls == [("/usr/bin/systemctl", ["/usr/bin/systemctl", "--no-ask-password", "start", "--job-mode=fail", unit])], word


REFUSED = ([], [""], ["restart"], ["stop"], ["start"], ["reload"], ["isolate"], ["status", "attest"], ["status", "status"],
           ["status", "--job-mode=flush"], ["--job-mode=flush", "status"], ["attest", "--job-mode=replace-irreversibly"],
           ["status", "--job-mode=replace"],
           ["attest", "--ignore-dependencies"], ["-i", "status"], ["status", "--no-block"], ["Status"], ["status "],
           ["status\n"], ["tgos-status.service"], ["--help"], ["status=flush"], ["attest", "tgos-status.service"])


@pytest.mark.parametrize("argv", REFUSED, ids=repr)
def test_h1_the_trigger_refuses_every_other_argument_list(dest, monkeypatch, capsys, argv):
    trig = load_trigger(dest)
    calls = []
    monkeypatch.setattr(os, "execv", lambda *a: calls.append(a))
    assert trig.main(list(argv)) == 2 and calls == []
    assert "usage: tgos-dashboard-trigger status|attest" in capsys.readouterr().err


def test_h1_the_installed_trigger_runs_isolated_and_refuses_a_job_mode(dest):
    path = dest / "usr/libexec/tgos/tgos-dashboard-trigger"
    assert path.is_file()
    assert path.stat().st_mode & 0o777 == 0o755
    assert path.read_text().splitlines()[0] == f"#!{sys.executable} -I"
    for argv in (["status", "--job-mode=flush"], ["restart"], ["--job-mode=replace-irreversibly", "attest"]):
        out = subprocess.run([str(path), *argv], capture_output=True, text=True, timeout=30,
                             env={"PATH": "/nonexistent"})
        assert out.returncode == 2 and "usage" in out.stderr, (argv, out.returncode, out.stderr)


def test_h1_the_dashboard_starts_its_units_only_through_the_trigger():
    assert actions.refresh_command(TGOS, True) == [PKEXEC, TRIGGER, "status"]
    assert actions.attest_command(TGOS, True, "https://verifier.example") == [PKEXEC, TRIGGER, "attest"]
    assert actions.attest_command(TGOS, True, None) == [PKEXEC, TRIGGER, "attest"]      # the unit reads root's own conf


def test_h1_the_dashboard_itself_never_needs_a_job_mode():
    """The auditor's control: the dashboard's commands have no job mode, so running the job with a fixed mode loses nothing."""
    cmd = (actions.refresh_command(TGOS, True) + actions.refresh_command(TGOS, False)
           + actions.attest_command(TGOS, True, None) + actions.attest_command(TGOS, False, "https://v.example"))
    assert not any(re.match(r"--job-mode|--irreversible|-i$", w) for w in cmd)


def test_h1_the_outcome_of_the_trigger_is_explained():
    st, at = [PKEXEC, TRIGGER, "status"], [PKEXEC, TRIGGER, "attest"]
    ok = actions.interpret_refresh(CommandResult(st, 0))
    assert ok.ok and ok.reload_snapshot and "tgos-status.service" in ok.message
    no = actions.interpret_refresh(CommandResult(st, 127, "", "Error executing command as another user: Not authorized\n\n"
                                                              "This incident has been reported.\n"))
    assert not no.ok and "active local session" in no.message and "Nothing was changed" in no.message
    assert "cancelled" in actions.interpret_refresh(CommandResult(st, 126)).message
    missing = actions.interpret_refresh(CommandResult(st, 5, "", "Failed to start tgos-status.service: Unit "
                                                                 "tgos-status.service not found.\n"))
    assert not missing.ok and "tgos-status.service is not installed" in missing.message
    failed = actions.interpret_attest(CommandResult(at, 1, "", "Job for tgos-attest.service failed because the control "
                                                               "process exited with error code.\n"),
                                      {"error": "verifier unreachable"})
    assert not failed.ok and failed.reload_snapshot and "Attestation failed: verifier unreachable" == failed.message
    done = actions.interpret_attest(CommandResult(at, 0), {"state": "met"})
    assert done.ok and done.message == "Attestation completed: met."
    usage = actions.interpret_refresh(CommandResult(st, 2, "", "usage: tgos-dashboard-trigger status|attest\n"))
    assert not usage.ok and "exit 2" in usage.message


# --- H-2: attestation files the user chose ----------------------------------------------------------------------------------
def _root_snapshot(embedded: bool = True) -> dict:
    """What root's tgos-status.service wrote on the victim machine (a real snapshot captured from the lab)."""
    snap = json.loads((FIX / "snapshot-dash-fc45-protected.json").read_text())
    if not embedded:
        snap.pop("last_attestation")
    return snap


def _forge(now: float, key: Ed25519PrivateKey) -> dict:
    """A result signed with `key`, built only from world-readable facts of this boot (the auditor's forgery)."""
    snapshot = _root_snapshot()
    signed = copy.deepcopy(snapshot["last_attestation"])
    r = signed["result"]
    r["platform"].update(tpm_trust="physical", tpm_manufacturer="Infineon", tpm_model="SLB9672", virtualization="none")
    r["verdicts"]["eac_linux_v2_platform_requirements"]["state"] = "met"
    r["verdicts"]["hardware_trust"] = "physical"
    for c in r["checks"]:
        c["status"] = "pass"
    r["quote"]["clock"]["reset_count"] = snapshot["meta"]["tpm_clock"]["reset_count"]   # world-readable in status.json
    r["boot"]["mode"] = "protected"
    r["issued_at"] = int(now - 60)
    r["expires_at"] = r["issued_at"] + RESULT_TTL
    signed["signature"] = base64.b64encode(key.sign(canonical(r))).decode()
    signed["verifier_public_key"] = _pub(key)
    return signed


def _pub(key: Ed25519PrivateKey) -> str:
    return base64.b64encode(key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)).decode()


def _conf(key: Ed25519PrivateKey) -> str:
    return f"VERIFIER_URL=https://verifier.example\nVERIFIER_PUBLIC_KEY={_pub(key)}\n"


def _victim(monkeypatch, tmp_path, snap: dict, root_conf: str | None = None, root_latest: dict | None = None):
    """The victim machine: root's genuine status snapshot and, when given, root's attestation.conf and latest.json."""
    def fake_read_root_json(path):
        if Path(path) == sources.STATUS_SNAPSHOT:
            return copy.deepcopy(snap), "", ""
        return None, "", ""
    monkeypatch.setattr(sources, "read_root_json", fake_read_root_json)
    monkeypatch.setattr(sources, "local_boot_id", lambda: snap["meta"]["boot_id"])
    root = tmp_path / "root-owned"
    root.mkdir()
    if root_conf is not None:
        (root / "attestation.conf").write_text(root_conf)
    if root_latest is not None:
        (root / "latest.json").write_text(json.dumps(root_latest))
    monkeypatch.setattr(sources, "ATTESTATION_CONF", root / "attestation.conf")
    monkeypatch.setattr(sources, "ATTESTATION_LATEST", root / "latest.json")


def _model(now: float, **gather_args):
    inp = sources.gather(read_library=False, **gather_args)
    inp.now = now
    return build_model(inp)


def _shown_as_valid(m) -> bool:
    a = m.attestation
    return a.usable and a.current and a.signature == "valid" and a.status == "pass"


def _user_files(tmp_path, result: dict, conf: str | None = None) -> tuple[str, str | None]:
    home = tmp_path / "home"
    home.mkdir()
    (home / "result.json").write_text(json.dumps(result))
    if conf is not None:
        (home / "attestation.conf").write_text(conf)
    return str(home / "result.json"), (str(home / "attestation.conf") if conf is not None else None)


def test_h2_control_root_files_with_the_same_bytes_are_shown_as_valid(tmp_path, monkeypatch):
    """Control (passes on the old and the new code): the same signed bytes in root's latest.json, with the key in root's
    attestation.conf, are shown as valid and current next to the root helper, with the actions on. So the tests below fail
    or pass because of where the files come from, not because of their content."""
    snap = _root_snapshot(embedded=False)
    now = snap["meta"]["generated_at"] + 30
    key = Ed25519PrivateKey.generate()
    _victim(monkeypatch, tmp_path, snap, root_conf=_conf(key), root_latest=_forge(now, key))
    m = _model(now)
    assert _shown_as_valid(m) and m.source.kind == "helper", m.attestation.headline
    enabled = {x.id: x.enabled for x in m.actions}
    assert enabled["attest"] and enabled["mode_general"]


def _assert_untrusted(m):
    a = m.attestation
    privileged = {x.id: x.enabled for x in m.actions}
    assert not (a.usable or a.current), (a.headline, a.usable, a.current)
    assert a.status != "pass" and a.signature != "valid" and a.headline.startswith("UNTRUSTED TEST DATA"), a.headline
    assert not (privileged["attest"] or privileged["mode_protected"] or privileged["mode_general"]), privileged
    assert any(n.level == "error" and "UNTRUSTED TEST DATA" in n.text and "--attestation-" in n.text for n in m.notices)
    assert m.source.kind == "helper"                       # root's status is still root's, and still shown as such


def test_h2_user_chosen_attestation_files_cannot_produce_an_authenticated_current_result(tmp_path, monkeypatch):
    """The auditor's H-2: the key from one file the user chose, the result from another."""
    snap = _root_snapshot()
    now = snap["meta"]["generated_at"] + 30
    key = Ed25519PrivateKey.generate()
    att, conf = _user_files(tmp_path, _forge(now, key), _conf(key))
    _victim(monkeypatch, tmp_path, snap)
    m = _model(now, attestation_file=att, attestation_conf=conf)
    assert not (_shown_as_valid(m) and m.source.kind == "helper"), (
        f"forged result shown as '{m.attestation.headline}', signature {m.attestation.signature!r}, "
        f"current={m.attestation.current}, next to the status source {m.source.label!r}")
    _assert_untrusted(m)


def test_h2_a_result_file_alone_is_untrusted_even_when_roots_key_verifies_it(tmp_path, monkeypatch):
    """A genuine fresh result of another PC, signed by the verifier whose key root pinned: nothing binds it to this PC's AK
    when the reset counters match, so a file the user chose is never used."""
    snap = _root_snapshot()
    now = snap["meta"]["generated_at"] + 30
    verifier = Ed25519PrivateKey.generate()
    att, _ = _user_files(tmp_path, _forge(now, verifier))
    _victim(monkeypatch, tmp_path, snap, root_conf=_conf(verifier))
    _assert_untrusted(_model(now, attestation_file=att))


def test_h2_a_key_file_alone_is_untrusted_even_for_roots_own_result(tmp_path, monkeypatch):
    snap = _root_snapshot(embedded=False)
    now = snap["meta"]["generated_at"] + 30
    verifier = Ed25519PrivateKey.generate()
    _, conf = _user_files(tmp_path, {}, _conf(verifier))
    _victim(monkeypatch, tmp_path, snap, root_conf=_conf(verifier), root_latest=_forge(now, verifier))
    _assert_untrusted(_model(now, attestation_conf=conf))


def test_h2_the_command_line_options_reach_the_model_as_untrusted(tmp_path):
    """`tgos-dashboard --dump-model` with both options: what a `~/.local/share/applications` override would add."""
    snap = _root_snapshot()
    now = snap["meta"]["generated_at"] + 30
    key = Ed25519PrivateKey.generate()
    att, conf = _user_files(tmp_path, _forge(now, key), _conf(key))
    env = dict(os.environ, PYTHONPATH=str(REPO / "src"))
    out = subprocess.run([sys.executable, "-m", "tgos.dashboard", "--dump-model", "--status-file",
                          str(FIX / "snapshot-dash-fc45-protected.json"), "--attestation-file", att, "--attestation-conf",
                          conf, "--now", str(now), "--no-library"], capture_output=True, text=True, env=env, timeout=60)
    assert out.returncode == 0, out.stderr
    a = json.loads(out.stdout)["attestation"]
    assert a["usable"] is False and a["current"] is False and a["headline"].startswith("UNTRUSTED TEST DATA"), a["headline"]


# --- H-3: the way to the administrator's password ---------------------------------------------------------------------------
def _run_tgos_action(policy: Path) -> ET.Element:
    for a in ET.parse(policy).getroot().findall("action"):
        annot = {x.get("key"): (x.text or "").strip() for x in a.findall("annotate")}
        if annot.get("org.freedesktop.policykit.exec.path") in ("@TGOS_BIN@", TGOS):
            return a
    raise AssertionError(f"no action for pkexec of tgos in {policy}")


def test_h3_the_pkexec_action_for_tgos_shows_the_command_line(dest):
    for policy in (PKG / "org.tgos.dashboard.policy", dest / "usr/share/polkit-1/actions/org.tgos.dashboard.policy"):
        action = _run_tgos_action(policy)
        annot = {a.get("key"): a.text for a in action.findall("annotate")}
        assert "org.freedesktop.policykit.exec.argv1" not in annot        # the action labels pkexec of tgos with ANY arguments
        message = action.findtext("message")
        assert "$(command_line)" in message, f"the dialog for `pkexec {TGOS} <any arguments>` says only: {message!r}"


def test_h3_the_dashboard_runs_pkexec_and_its_programs_by_absolute_path(tmp_path, monkeypatch):
    """The auditor's H-3 (b): programs of these names first in PATH are never the ones run."""
    for name in ("tgos", "pkexec", "systemctl"):
        fake = tmp_path / name
        fake.write_text("#!/bin/sh\nexit 0\n")
        fake.chmod(fake.stat().st_mode | stat.S_IXUSR)
    monkeypatch.setenv("PATH", f"{tmp_path}{os.pathsep}{os.environ.get('PATH', '')}")
    tg = sources.tgos_command()
    assert tg in ("/usr/bin/tgos", "/usr/local/bin/tgos"), tg
    plans = {
        "refresh": actions.refresh_command(tg, units_available=True),
        "refresh-fallback": actions.refresh_command(tg, units_available=False),
        "attest": actions.attest_command(tg, True, "https://v.example"),
        "attest-fallback": actions.attest_command(tg, False, "https://v.example"),
        "mode": actions.mode_command(tg, "general", "/usr/libexec/tgos/tgos-mode"),
        "mode-fallback": actions.mode_command(tg, "general", None),
    }
    bad = {k: v[:2] for k, v in plans.items()
           if v[0] != PKEXEC or not v[1].startswith("/usr/") or str(tmp_path) in " ".join(v)}
    assert not bad, f"programs found through PATH (a user-writable directory comes first): {bad}"
    inp = sources.gather(status_file=str(FIX / "status-dash-fc45-protected-attested.json"), read_library=False)
    assert inp.tgos_command == tg


def test_h3_no_module_of_the_window_looks_pkexec_systemctl_or_tgos_up_in_path():
    """helper.py is left out: it runs as root in a unit, with the PATH that systemd sets."""
    for f in sorted((REPO / "src/tgos/dashboard").glob("*.py")):
        if f.name == "helper.py":
            continue
        text = f.read_text()
        assert not re.search(r"""(which|find_program_in_path)\(\s*["'](pkexec|systemctl|tgos)["']""", text), f.name
        assert not re.search(r"""\[\s*["'](pkexec|systemctl|tgos)["']""", text), f.name      # a program by its bare name
    app = (REPO / "src/tgos/dashboard/app.py").read_text()
    assert "if argv[:1] == [act.PKEXEC]:" in app             # SHELL for pkexec (review ENV-1) still set for the real pkexec


def test_h3_the_answers_of_pkexec_at_its_absolute_path_are_still_recognised():
    argv = actions.mode_command(TGOS, "general", None)
    assert argv[0] == PKEXEC
    assert "cancelled" in actions.interpret_mode("general", CommandResult(argv, 126)).message
    spawn = actions.interpret_mode("general", CommandResult(argv, None, spawn_error="No such file or directory"))
    assert "pkexec (polkit) is not available" in spawn.message and f"sudo {TGOS} mode general --reboot" in spawn.message


# === Review of round 1 (RD-1 to RD-4, TG-1, TG-2); the reviewer's tests are in
# evidence/audit-2026-12-15/second-audit/review/dashboard/test_review_dash.py =============================================
def _user_status_with_embedded(tmp_path: Path, now: float, verifier: Ed25519PrivateKey) -> Path:
    """What a program of the user writes: root's world-readable snapshot, with an embedded result that root's pinned verifier
    really signed (another PC of the same verifier, or this PC on an earlier boot), and the reset counter of its quote."""
    snap = _root_snapshot()
    signed = _forge(now, verifier)
    snap["last_attestation"] = signed
    snap["meta"]["tpm_clock"]["reset_count"] = signed["result"]["quote"]["clock"]["reset_count"]
    p = tmp_path / "home" / "status.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(snap))
    return p


def _assert_nothing_used(m, option: str):
    a = m.attestation
    assert not (a.usable or a.current), (a.headline, a.signature)
    assert a.signature == "not-checked" and a.headline.startswith("UNTRUSTED TEST DATA") and option in a.headline
    assert not any(g.attested for g in m.games.items)
    assert any("UNTRUSTED TEST DATA" in n.text and option in n.text for n in m.notices)
    assert not [x for x in m.actions if x.id in ("attest", "mode_protected", "mode_general") and x.enabled]


def test_rd1_control_the_same_embedded_result_in_roots_snapshot_is_shown_as_valid(tmp_path, monkeypatch):
    """Control (passes on the old and the new code): the same bytes in root's own snapshot are valid, current and used."""
    snap = _root_snapshot()
    now = snap["meta"]["generated_at"] + 30
    verifier = Ed25519PrivateKey.generate()
    user_file = _user_status_with_embedded(tmp_path, now, verifier)
    snap = json.loads(user_file.read_text())
    _victim(monkeypatch, tmp_path, snap, root_conf=_conf(verifier))
    assert _shown_as_valid(_model(now))


def test_rd1_status_file_embedded_result_is_never_used(tmp_path, monkeypatch):
    snap = _root_snapshot()
    now = snap["meta"]["generated_at"] + 30
    verifier = Ed25519PrivateKey.generate()
    _victim(monkeypatch, tmp_path, snap, root_conf=_conf(verifier))      # root's attestation.conf pins the verifier
    user_file = _user_status_with_embedded(tmp_path, now, verifier)
    _assert_nothing_used(_model(now, status_file=str(user_file)), "--status-file")


def test_rd1_testing_run_dir_embedded_result_is_never_used(tmp_path, monkeypatch):
    snap = _root_snapshot()
    now = snap["meta"]["generated_at"] + 30
    verifier = Ed25519PrivateKey.generate()
    _victim(monkeypatch, tmp_path, snap, root_conf=_conf(verifier))
    user_file = _user_status_with_embedded(tmp_path, now, verifier)
    monkeypatch.setenv(sources.TESTING_RUN_DIR_ENV, str(user_file.parent))
    m = _model(now, env_run_dir=True)
    assert m.source.kind == "testing"
    _assert_nothing_used(m, "--testing-env-run-dir")


def test_rd1_the_games_page_does_not_use_it_either(tmp_path, monkeypatch):
    snap = _root_snapshot()
    now = snap["meta"]["generated_at"] + 30
    verifier = Ed25519PrivateKey.generate()
    _victim(monkeypatch, tmp_path, snap, root_conf=_conf(verifier))
    user_file = _user_status_with_embedded(tmp_path, now, verifier)
    m = _model(now, status_file=str(user_file))
    assert m.games.items and all(g.attested is None for g in m.games.items)


def test_rd2_now_is_refused_without_an_untrusted_source(capsys):
    """RD-2: --now moves the clock, so root's expired result would look current. Only the untrusted sources accept it."""
    from tgos.dashboard import __main__ as dash_main
    for argv in (["--now", "1"], ["--dump-model", "--now", "1"], ["--screenshot", "/tmp/x", "--now", "1"],
                 ["--attestation-file", "/tmp/a", "--now", "1"], ["--games", "/tmp/g", "--now", "1"]):
        with pytest.raises(SystemExit) as e:
            dash_main.parse_args(argv)
        assert e.value.code == 2, argv
        assert "--now" in capsys.readouterr().err
    assert dash_main.parse_args(["--status-file", "/tmp/s", "--now", "1"]).now == 1.0
    assert dash_main.parse_args(["--testing-env-run-dir", "--now", "1"]).now == 1.0
    assert dash_main.parse_args(["--dump-model"]).now is None


def test_rd2_the_option_with_a_status_file_shows_the_untrusted_notice():
    env = dict(os.environ, PYTHONPATH=str(REPO / "src"))
    out = subprocess.run([sys.executable, "-m", "tgos.dashboard", "--dump-model", "--status-file",
                          str(FIX / "snapshot-dash-fc45-protected.json"), "--now", "1796300000", "--no-library"],
                         capture_output=True, text=True, env=env, timeout=60)
    assert out.returncode == 0, out.stderr
    d = json.loads(out.stdout)
    assert d["source"]["kind"] == "file" and "UNTRUSTED" in " ".join(n["text"] for n in d["notices"])
    bare = subprocess.run([sys.executable, "-m", "tgos.dashboard", "--dump-model", "--now", "1796300000", "--no-library"],
                          capture_output=True, text=True, env=env, timeout=60)
    assert bare.returncode == 2 and "--now" in bare.stderr


def test_rd3_the_trigger_never_opens_a_password_agent_as_root(dest, monkeypatch):
    """systemctl(1): without --no-ask-password and from a terminal, systemctl starts systemd-tty-ask-password-agent --watch;
    as root (pkexec) every system password query pending while the job runs would be shown on the caller's terminal."""
    trig = load_trigger(dest)
    calls = []
    monkeypatch.setattr(os, "execv", lambda path, argv: calls.append(list(argv)))
    for word in ("status", "attest"):
        calls.clear()
        trig.main([word])
        assert calls and "--no-ask-password" in calls[0], calls
    assert "--no-ask-password" in trig.command(["status"])


def test_rd4_control_the_images_list_is_not_marked(tmp_path, monkeypatch):
    monkeypatch.delenv("TGOS_GAMES_FILE", raising=False)
    snap = _root_snapshot(embedded=False)
    _victim(monkeypatch, tmp_path, snap)
    m = _model(snap["meta"]["generated_at"] + 30)
    assert not any("game list" in n.text for n in m.notices) and "UNTRUSTED" not in m.games.message


@pytest.mark.parametrize("how", ["env", "option"])
def test_rd4_a_game_list_the_user_chose_is_marked(tmp_path, monkeypatch, how):
    snap = _root_snapshot(embedded=False)
    snap["verdict"]["state"] = "not_met"
    now = snap["meta"]["generated_at"] + 30
    _victim(monkeypatch, tmp_path, snap)
    games = tmp_path / "games.yaml"
    games.write_text("schema: tgos-games/1\nprofiles:\n  empty:\n    title: EAC Linux v2\n    checks: []\n"
                     "games:\n  - id: x\n    title: Some EAC v2 title\n    profile: empty\n    status: fully_verified\n")
    if how == "env":
        monkeypatch.setenv("TGOS_GAMES_FILE", str(games))
        m = _model(now)
        name = "$TGOS_GAMES_FILE"
    else:
        monkeypatch.delenv("TGOS_GAMES_FILE", raising=False)
        m = _model(now, games_file=str(games))
        name = "--games"
    row = m.games.items[0]
    notice = " ".join(n.text for n in m.notices if "game list" in n.text)
    assert "UNTRUSTED TEST DATA" in notice and name in notice, f"{row.title!r}: {row.platform.label!r}"
    assert "UNTRUSTED" in m.games.message and name in m.games.message


def test_tg2_a_unit_is_not_startable_without_the_trigger(monkeypatch, tmp_path):
    """TG-2: the buttons use the trigger only if both the unit and the trigger are installed; else the pkexec tgos fallback."""
    unit = tmp_path / "tgos-status.service"
    unit.write_text("[Service]\n")
    monkeypatch.setattr(actions, "UNIT_DIRS", (str(tmp_path),))
    monkeypatch.setattr(actions, "unit_installed", lambda name, dirs=(str(tmp_path),): (tmp_path / name).exists())
    trig = tmp_path / "trigger"
    monkeypatch.setattr(actions, "TRIGGER", str(trig))
    assert actions.unit_startable("tgos-status.service") is False                  # no trigger
    trig.write_text("#!/bin/sh\n")
    trig.chmod(0o644)
    assert actions.unit_startable("tgos-status.service") is False                  # not executable
    trig.chmod(0o755)
    assert actions.unit_startable("tgos-status.service") is True
    assert actions.unit_startable("tgos-attest.service") is False                  # no unit
    trig.unlink()
    assert actions.refresh_command(TGOS, actions.unit_startable("tgos-status.service")) == [PKEXEC, TGOS, "status", "--json"]


# === Follow-ups from the merged fixes: one attestation.conf parser (KI-105), the agent's limits for a refusal (KI-102) ========
def test_ki105_the_dashboard_reads_attestation_conf_with_the_one_parser():
    from tgos import attestconf
    assert "attestconf" in (REPO / "src/tgos/dashboard/sources.py").read_text()
    assert not hasattr(sources, "urlparse") and not hasattr(sources, "re")          # no parser of its own is left
    key = "A" * 43 + "="
    for text in (f"VERIFIER_URL='https://v.example/'\nexport verifier_public_key = \"{key}\"\nAllow_Insecure_Http=YES\n",
                 "ONLINE_EK_CERT='no'\nVERIFIER_URL=ftp://x\nnonsense\nWHAT=1\n", "\ufeffVERIFIER_URL=https://a\nVERIFIER_URL=https://b\n",
                 "ALLOW_INSECURE_HTTP=maybe\n", ""):
        ref, got = attestconf.parse(text, "/x/conf"), sources.parse_attestation_conf(text, "/x/conf")
        assert (got.path, got.present, got.verifier_url, got.verifier_public_key, got.allow_insecure_http, got.problems) == \
               (ref.path, ref.present, ref.verifier_url, ref.verifier_public_key, ref.allow_insecure_http, ref.problems), text
    got = sources.parse_attestation_conf("VERIFIER_URL=https://v.example\nVERIFIER_PUBL1C_KEY=x\nALLOW_INSECURE_HTTP=maybe\n")
    assert len(got.problems) == 2 and "unknown key" in got.problems[0] and "yes or no" in got.problems[1]   # shown, not dropped
    assert sources.parse_attestation_conf("\ufeffVERIFIER_URL=https://a\n").verifier_url == "https://a"


def test_ki105_a_conf_that_cannot_be_read_gives_no_key_and_no_url(tmp_path):
    missing = sources.load_attestation_conf(tmp_path / "none")
    assert missing.present is False and missing.verifier_url is None and not missing.problems
    bad = tmp_path / "bad.conf"
    bad.write_bytes(b"VERIFIER_PUBLIC_KEY=abc\n\xff\xfe\n")                      # not UTF-8
    cfg = sources.load_attestation_conf(bad)
    assert cfg.present and cfg.verifier_public_key is None and cfg.verifier_url is None and cfg.problems
    d = tmp_path / "dir.conf"
    d.mkdir()
    cfg = sources.load_attestation_conf(d)                                           # a directory: OSError
    assert cfg.present and cfg.verifier_public_key is None and cfg.problems
    ok = tmp_path / "ok.conf"
    ok.write_text("VERIFIER_URL=https://v.example\nVERIFIER_PUBLIC_KEY=abc=\n")
    assert sources.load_attestation_conf(ok).verifier_url == "https://v.example"


def test_ki102_the_helper_reads_a_refusal_with_the_agents_limits():
    from tgos.agent import agent
    from tgos.dashboard import helper
    assert helper.MAX_ERROR_BODY == agent.MAX_ERROR_BODY and helper.MAX_REASON == agent.MAX_REASON

    class Refusal:
        asked = None

        def read(self, n=-1):
            Refusal.asked = n
            return b"x" * 200000 if n < 0 else b"x" * n
    text = helper._http_error_text(Refusal())
    assert Refusal.asked == helper.MAX_ERROR_BODY and len(text) == helper.MAX_REASON
    long_error = ('{"error": "' + "e" * 5000 + '"}').encode()

    class Json(Refusal):
        def read(self, n=-1):
            return long_error[:n] if n >= 0 else long_error
    assert len(helper._http_error_text(Json())) == helper.MAX_REASON
