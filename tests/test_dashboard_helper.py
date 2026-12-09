"""Root helper (tgos.dashboard.helper) and privileged-action logic (tgos.dashboard.actions); no root, no TPM needed."""
from __future__ import annotations

import argparse
import contextlib
import io
import json
import os
import stat
import urllib.error
from pathlib import Path

import pytest

from tgos.dashboard import actions as act
from tgos.dashboard import helper
from tgos.dashboard.actions import CommandResult

FIX = Path(__file__).parent / "fixtures"

READCLOCK = """time: 3112806
clock_info:
  clock: 3112806
  reset_count: 7
  restart_count: 0
  safe: yes
"""


def test_parse_readclock():
    assert helper.parse_readclock(READCLOCK) == ({"reset_count": 7, "restart_count": 0}, "")
    assert helper.parse_readclock("garbage")[0] is None


def test_run_tgos_status_captures_exactly_what_the_cli_prints(monkeypatch):
    from tgos import cli
    real = json.loads((FIX / "status-dash-fc45-protected-attested.json").read_text())

    def fake_main(argv):
        assert argv == ["status", "--json"]
        print(json.dumps(real, indent=2))
        return 0
    monkeypatch.setattr(cli, "main", fake_main)
    assert helper.run_tgos_status() == (real, 0)


def test_snapshot_adds_meta_and_keeps_status_verbatim():
    real = json.loads((FIX / "status-fc45-generic-general.json").read_text())
    snap = helper.build_snapshot(runner=lambda: (json.loads(json.dumps(real)), 1),
                                 meta_fn=lambda rc, err: {"status_exit_code": rc, "error": err})
    assert {k: v for k, v in snap.items() if k != "meta"} == real
    assert snap["meta"] == {"status_exit_code": 1, "error": ""}


def test_snapshot_on_collector_failure_is_an_error_not_a_status():
    def boom():
        raise RuntimeError("event log truncated")
    snap = helper.build_snapshot(runner=boom, meta_fn=lambda rc, err: {"error": err})
    assert snap["checks"] == [] and snap["verdict"] is None
    assert "RuntimeError: event log truncated" in snap["meta"]["error"]


def test_collect_meta_fields(monkeypatch):
    monkeypatch.setattr(helper, "read_tpm_clock", lambda: ({"reset_count": 3, "restart_count": 0}, ""))
    m = helper.collect_meta(0, "", now=100)
    assert m["format"] == "tgos-status-snapshot/1" and m["generated_at"] == 100 and m["status_exit_code"] == 0
    assert m["tpm_clock"] == {"reset_count": 3, "restart_count": 0}
    assert m["euid"] == os.geteuid() and m["kernel_release"] == os.uname().release
    assert "tgos status --json" in m["generator"]["source"]


def test_write_atomic_world_readable(tmp_path):
    out = tmp_path / "run" / "status.json"
    helper.write_atomic(out, {"a": 1})
    assert json.loads(out.read_text()) == {"a": 1}
    assert stat.S_IMODE(out.stat().st_mode) == 0o644
    assert [p.name for p in out.parent.iterdir()] == ["status.json"]          # no temp files left behind


def test_helper_refuses_unprivileged_runs(monkeypatch):
    monkeypatch.setattr(helper.os, "geteuid", lambda: 1000)
    with pytest.raises(SystemExit) as exc:
        helper.main(["status", "--output", "/nonexistent/x.json"])
    assert "must run as root" in str(exc.value)


def _attest_args(tmp_path, conf_text):
    conf = tmp_path / "attestation.conf"
    if conf_text is not None:
        conf.write_text(conf_text)
    return argparse.Namespace(allow_unprivileged=True, config=str(conf), output=str(tmp_path / "status.json"),
                              run_record=str(tmp_path / "attest-last.json"))


def test_attest_without_verifier_records_error(tmp_path, monkeypatch):
    monkeypatch.setattr(helper, "build_snapshot", lambda: {"checks": [], "meta": {}})
    args = _attest_args(tmp_path, None)
    with contextlib.redirect_stdout(io.StringIO()):
        assert helper.cmd_attest(args) == 3
    rec = json.loads(Path(args.run_record).read_text())
    assert rec["ok"] is False and "VERIFIER_URL" in rec["error"]
    assert Path(args.output).exists()                                       # snapshot refreshed anyway


def test_attest_unreachable_verifier_records_error(tmp_path, monkeypatch):
    import tgos.agent.agent as agent
    monkeypatch.setattr(helper, "build_snapshot", lambda: {"checks": [], "meta": {}})

    def refuse(url, **kw):
        assert url == "http://127.0.0.1:9"
        raise urllib.error.URLError("connection refused")
    monkeypatch.setattr(agent, "attest", refuse)
    args = _attest_args(tmp_path, "VERIFIER_URL=http://127.0.0.1:9\n")
    with contextlib.redirect_stdout(io.StringIO()):
        assert helper.cmd_attest(args) == 1
    rec = json.loads(Path(args.run_record).read_text())
    assert rec["ok"] is False and "verifier unreachable" in rec["error"] and rec["verifier_url"] == "http://127.0.0.1:9"


def test_attest_success_records_state(tmp_path, monkeypatch):
    import tgos.agent.agent as agent
    signed = json.loads((FIX / "status-dash-fc45-protected-attested.json").read_text())["last_attestation"]
    key = signed["verifier_public_key"]
    monkeypatch.setattr(helper, "build_snapshot", lambda: {"checks": [], "meta": {}})
    seen = {}

    def fake_attest(url, **kw):
        seen.update(kw)       # the helper hands the pin and the http allowance from ITS config file to the agent
        return dict(signed, agent_check="authenticated" if kw.get("pinned_key") == key else "unauthenticated")
    monkeypatch.setattr(agent, "attest", fake_attest)
    args = _attest_args(tmp_path, f"VERIFIER_URL=http://10.0.2.2:8080\nVERIFIER_PUBLIC_KEY={key}\nALLOW_INSECURE_HTTP=yes\n")
    with contextlib.redirect_stdout(io.StringIO()):
        assert helper.cmd_attest(args) == 0
    rec = json.loads(Path(args.run_record).read_text())
    assert rec["ok"] is True and rec["authenticated"] is True and rec["state"] == "met_on_virtual_tpm"
    assert seen == {"pinned_key": key, "allow_insecure_http": True}
    # no pinned key: the result is NOT authenticated, so the run is not a success (exit 5) - review verifier-4/agent-7
    args = _attest_args(tmp_path, "VERIFIER_URL=http://10.0.2.2:8080\nALLOW_INSECURE_HTTP=yes\n")
    with contextlib.redirect_stdout(io.StringIO()):
        assert helper.cmd_attest(args) == 5
    rec = json.loads(Path(args.run_record).read_text())
    assert rec["ok"] is False and rec["authenticated"] is False and "NOT authenticated" in rec["error"]


# --- actions -------------------------------------------------------------------------------------------------------
def test_command_plans():
    assert act.refresh_command("/usr/bin/tgos", True) == ["systemctl", "start", "tgos-status.service"]
    assert act.refresh_command("/usr/bin/tgos", True, interactive=False) == \
        ["systemctl", "start", "--no-ask-password", "tgos-status.service"]
    assert act.refresh_command("/usr/bin/tgos", False) == ["pkexec", "/usr/bin/tgos", "status", "--json"]
    assert act.attest_command("/usr/bin/tgos", True, None) == ["systemctl", "start", "tgos-attest.service"]
    assert act.attest_command("/usr/bin/tgos", False, None) is None
    assert act.attest_command("/usr/bin/tgos", False, "http://v") == \
        ["pkexec", "/usr/bin/tgos", "attest", "--verifier", "http://v", "--json"]
    assert act.mode_command("/usr/bin/tgos", "general") == ["pkexec", "/usr/bin/tgos", "mode", "general", "--reboot"]
    # the image's dedicated pkexec helper (polkit action org.tgos.mode.switch) is preferred when installed
    assert act.mode_command("/usr/bin/tgos", "protected", act.MODE_HELPER) == \
        ["pkexec", "/usr/libexec/tgos/tgos-mode", "protected", "--reboot"]
    with pytest.raises(ValueError):
        act.mode_command("/usr/bin/tgos", "fastboot")


def test_unit_installed(tmp_path):
    (tmp_path / "tgos-status.service").write_text("[Unit]\n")
    assert act.unit_installed("tgos-status.service", dirs=(str(tmp_path),))
    assert not act.unit_installed("tgos-attest.service", dirs=(str(tmp_path),))


def test_interpret_refresh():
    ok = act.interpret_refresh(CommandResult(["systemctl", "start", "tgos-status.service"], 0))
    assert ok.ok and ok.reload_snapshot
    denied = act.interpret_refresh(CommandResult(["systemctl", "start", "tgos-status.service"], 1, "",
                                                 "Failed to start tgos-status.service: Access denied"))
    assert not denied.ok and "polkit" in denied.message
    real = (FIX / "status-fc45-generic-general.json").read_text()
    out = act.interpret_refresh(CommandResult(["pkexec", "/usr/bin/tgos", "status", "--json"], 1, real))
    assert out.ok and out.status["verdict"]["state"] == "not_met"          # exit 1 = verdict not met, still data
    assert "cancelled" in act.interpret_refresh(CommandResult(["pkexec", "x"], 126)).message
    assert "Not authorized" in act.interpret_refresh(CommandResult(["pkexec", "x"], 127)).message
    missing = act.interpret_refresh(CommandResult(["pkexec", "x"], None, spawn_error="No such file or directory"))
    assert not missing.ok and "sudo x" in missing.message
    assert not act.interpret_refresh(CommandResult(["pkexec", "x"], 1, "Traceback...")).ok


def _argparse_invalid_choice_stderr() -> str:
    """The error this Python's argparse prints for an unregistered sub-command (generated, not executed)."""
    p = argparse.ArgumentParser(prog="tgos")
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("status", "attest", "verifier", "verify-result"):
        sub.add_parser(name)
    err = io.StringIO()
    with contextlib.redirect_stderr(err), pytest.raises(SystemExit):
        p.parse_args(["mode", "protected", "--reboot"])
    return err.getvalue()


def test_interpret_mode_switch():
    argv = act.mode_command("/usr/bin/tgos", "protected")
    no_mode = act.interpret_mode("protected", CommandResult(argv, 2, "", _argparse_invalid_choice_stderr()))
    assert not no_mode.ok and "no `tgos mode` command" in no_mode.message and "boot menu" in no_mode.message
    assert act.interpret_mode("protected", CommandResult(argv, 0)).ok
    assert "cancelled" in act.interpret_mode("general", CommandResult(argv, 126)).message
    fail = act.interpret_mode("general", CommandResult(argv, 1, "", "error: no General mode entry available\n"))
    assert not fail.ok and "no General mode entry" in fail.message and "Nothing was restarted" in fail.message
    assert "pkexec" in act.interpret_mode("general", CommandResult(argv, None, spawn_error="not found")).message
    # real pkexec stderr on dash-fc45 without a terminal or agent (evidence/dashboard/vm-session/pkexec-pkcheck-followup.txt)
    no_agent = ("Error creating textual authentication agent: Error opening current controlling terminal for the "
                "process (`/dev/tty'): No such device or address")
    out = act.interpret_mode("protected", CommandResult(argv, 127, "", no_agent))
    assert not out.ok and "No polkit authentication agent" in out.message and "Nothing was changed" in out.message


def test_interpret_attest():
    unit = ["systemctl", "start", "tgos-attest.service"]
    assert act.interpret_attest(CommandResult(unit, 0), {"ok": True, "state": "met_on_virtual_tpm"}).message == \
        "Attestation completed: met_on_virtual_tpm."
    bad = act.interpret_attest(CommandResult(unit, 1, "", "Job failed"), {"ok": False, "error": "verifier unreachable: refused"})
    assert not bad.ok and "verifier unreachable" in bad.message
    doc = json.loads((FIX / "status-dash-fc45-default-attested.json").read_text())["last_attestation"]
    out = act.interpret_attest(CommandResult(["pkexec", "/usr/bin/tgos", "attest"], 1,
                                             json.dumps(dict(doc, agent_check="authenticated"))))
    assert out.ok and "not_met" in out.message
    # `tgos attest` without a pinned key exits 5: the result is not an attestation the dashboard may report
    unauth = act.interpret_attest(CommandResult(["pkexec", "/usr/bin/tgos", "attest"], 5,
                                                json.dumps(dict(doc, agent_check="unauthenticated"))))
    assert not unauth.ok and "NOT authenticated" in unauth.message
    assert not act.interpret_attest(CommandResult(["pkexec", "/usr/bin/tgos", "attest"], 1, json.dumps(doc))).ok
    err = act.interpret_attest(CommandResult(["pkexec", "/usr/bin/tgos", "attest"], 2, '{"error": "EK certificate required"}'))
    assert not err.ok and "EK certificate required" in err.message
