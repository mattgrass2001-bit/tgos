"""Ordinary, honest machines that differ from the lab VM (review of 2026-12-08, DEVELOPMENT.md E-052; the ids are the review's).

The statuses did not change, except that three harmless IOMMU words pass (U4). What changed is mostly advice: it must be something that can help on the machine it
is shown on. The rest: a refused restart that left General mode armed, login shells that pkexec refuses, old dashboard pages, and Bazzite's restart at
the first start."""
from __future__ import annotations

import os
import stat
import subprocess
import types
from pathlib import Path

import pytest

from tgos import mode as md
from tgos.dashboard import model as dm
from tgos.dashboard.actions import CommandResult, interpret_mode
from tgos.policy import measured
from tgos.policy.checks import FAIL, PASS, EvalContext, RuntimeState, evaluate

from test_bootentries import OGC_CONFIG, _gen_kargs, system  # noqa: F401
from test_cmdline_semantics import CLEAN_RUNTIME, PROTECTED, STOCK_ARGV, WK, appraise, without
from test_dashboard_model import NOW, make, status

REPO = Path(__file__).resolve().parents[1]
FILES = Path(os.environ.get("TGOS_TEST_IMAGE_FILES") or REPO / "image" / "files")
RESTORE = "ujust tgos-restore-parameters"
JUST = "usr/share/ublue-os/just/60-custom.just"


def lost(*names: str) -> list[str]:
    """The protected command line without these parameters, as after `rpm-ostree kargs --delete`."""
    return STOCK_ARGV + [a for a in PROTECTED if a.partition("=")[0] not in names]


# --- U2: the default entry has lost a parameter; a restart can never help ----------------------------------------------------------------

@pytest.mark.parametrize("name, check, param", [
    ("lockdown", "K-3", "lockdown=integrity"), ("sysctl.kernel.kexec_load_disabled", "K-4", "sysctl.kernel.kexec_load_disabled=1"),
    ("intel_iommu", "IO-1", "intel_iommu=on"), ("iommu.passthrough", "IO-1", "iommu.passthrough=0")])
def test_a_lost_parameter_is_named_and_put_back(name, check, param):
    _, c, v = appraise(lost(name), "local", cpu_vendor="GenuineIntel")
    assert v["state"] == "not_met" and check in v["failing"]
    advice = c[check].remediation
    assert f"has lost {param}" in advice and RESTORE in advice and f"--append-if-missing={param}" in advice, advice
    assert "firmware setup" not in advice, advice                                  # the DMAR table is there: nothing is wrong with the firmware


def test_k2_names_both_parameters():
    _, c, v = appraise(lost("lockdown", "module.sig_enforce"), "local", sig_enforce=False, lockdown="none")
    assert "K-2" in v["failing"] and "has lost lockdown=integrity module.sig_enforce=1" in c["K-2"].remediation, c["K-2"].remediation


def test_a_system_that_never_had_the_parameters():
    """Came to TGOS with `rpm-ostree rebase`: no marker, no parameters."""
    _, c, v = appraise(STOCK_ARGV, "local")
    for i in ("K-3", "K-4", "IO-1", "PM-1"):
        assert RESTORE in c[i].remediation and "default start of TGOS" in c[i].remediation, (i, c[i].remediation)
    assert "another distribution" in c["K-3"].remediation                          # tgos status also runs elsewhere


def test_general_mode_is_still_told_to_restart_only():
    _, c, _ = appraise(STOCK_ARGV + ["tgos.mode=general"], "local")
    for i in ("K-3", "K-4", "IO-1", "PM-1"):
        assert "Restart" in c[i].remediation and RESTORE not in c[i].remediation, (i, c[i].remediation)
    assert "firmware setup" not in c["IO-1"].remediation
    _, c, _ = appraise(STOCK_ARGV + ["tgos.mode=general"], "local", dmar_or_ivrs_present=False)
    assert "firmware setup" in c["IO-1"].remediation


def test_vt_d_off_in_the_firmware_is_still_named():
    _, c, v = appraise(STOCK_ARGV + PROTECTED, "local", iommu_groups=0, iommu_domain_types=[], dmar_or_ivrs_present=False)
    assert v["failing"] == ["IO-1"] and c["IO-1"].remediation.startswith("Enable VT-d / AMD-Vi (IOMMU) in firmware setup"), c["IO-1"].remediation
    assert RESTORE not in c["IO-1"].remediation


def test_an_unsigned_module_is_not_answered_with_kernel_parameters():
    _, c, v = appraise(STOCK_ARGV + PROTECTED, "local", tainted=1 << 13)
    assert v["failing"] == ["K-2"] and "without a valid signature" in c["K-2"].remediation and "lockdown" not in c["K-2"].remediation


@pytest.mark.parametrize("keep_marker", [True, False])
def test_the_restore_recipe_adds_exactly_the_parameters_of_the_image(tmp_path, keep_marker):
    proc, toml = _gen_kargs(tmp_path, OGC_CONFIG)
    assert proc.returncode == 0, proc.stderr
    body = (FILES / JUST).read_text(encoding="utf-8").split("\ntgos-restore-parameters:\n", 1)[1].split("\n\n", 1)[0]
    body = body.replace("/usr/lib/bootc/kargs.d/10-tgos-protected.toml", str(toml if keep_marker else tmp_path / "missing.toml"))
    script = tmp_path / "recipe"
    script.write_text("\n".join(line.removeprefix("    ") for line in body.splitlines()) + "\n")
    fake = tmp_path / "bin" / "pkexec"
    fake.parent.mkdir()
    fake.write_text('#!/bin/sh\necho "SHELL=$SHELL"\nfor a in "$@"; do echo "$a"; done\n')
    fake.chmod(fake.stat().st_mode | stat.S_IXUSR)
    r = subprocess.run(["bash", str(script)], capture_output=True, text=True, env={**os.environ, "SHELL": "/home/linuxbrew/zsh", "PATH": f"{fake.parent}:{os.environ['PATH']}"})
    if not keep_marker:
        assert r.returncode == 1 and "no list" in r.stdout
        return
    out = r.stdout.splitlines()
    from tgos import bootentries as be
    want = be.load_kargs_toml(toml, arch="x86_64")
    assert r.returncode == 0 and out[:4] == ["SHELL=/usr/bin/bash", "rpm-ostree", "kargs", "--unchanged-exit-77"], (out, r.stderr)
    assert out[4:-1] == [f"--append-if-missing={k}" for k in want] and len(want) == 19 and "module_blacklist=ryzen_smu" in want and "proc_mem.force_override=ptrace" in want and "tgos.mode=protected" in want and "systemd.import_credentials=no" in want and "ima_policy=critical_data" in want


# --- HW-1, HW-2, HW-3: the firmware's log ---------------------------------------------------------------------------------------------------

def no_log(detail: str):
    ctx = EvalContext(mode="local", log_bound=False, log_detail=detail)
    return {c.id: c for c in evaluate(None, RuntimeState(**CLEAN_RUNTIME), WK, ctx)}


@pytest.mark.parametrize("detail", ["Event log malformed or without a SHA-256 bank: bank sha256 not present in event log",
                                    "Event log malformed or without a SHA-256 bank: first event is not EV_NO_ACTION; SHA1-only (legacy) logs are not supported"])
def test_a_tpm_without_sha256_values_gets_the_setting_that_helps(detail):
    c = no_log(detail)
    assert c["MB-1"].status == FAIL and "SHA-256 PCR bank" in c["MB-1"].remediation and "BitLocker" in c["MB-1"].remediation
    for i in ("K-3", "K-4"):                  # used to say: add lockdown=integrity, on a machine whose line has it
        assert c[i].status == FAIL and "solve MB-1" in c[i].remediation and "lockdown=integrity" not in c[i].remediation, (i, c[i].remediation)


def test_no_log_at_all():
    c = no_log("Event log unreadable (run as root) or not provided by firmware.")
    advice = c["MB-1"].remediation
    assert "hands over no log" in advice and "sudo" in advice
    # KI-282: since Linux 7.3.8 a kexec ends here too, on a PC whose firmware is in order, so the full restart is named before the firmware
    assert 0 < advice.index("started by kexec") < advice.index("restart the PC fully") < advice.index("update the firmware")


def test_a_firmware_log_that_does_not_match_the_tpm():
    """Known from PCR 5 (missing ExitBootServices events) and PCR 0 (a few AMD systems): still not met, but the advice is about the firmware."""
    mb, _, _ = appraise(STOCK_ARGV + PROTECTED)
    c = {x.id: x for x in evaluate(mb, RuntimeState(**CLEAN_RUNTIME), WK, EvalContext(mode="local", log_bound=False, log_detail="Replay mismatch in PCR [5]; unreadable PCR []."))}
    assert c["MB-1"].status == FAIL and "firmware bug" in c["MB-1"].remediation and "fTPM" in c["MB-1"].remediation, c["MB-1"].remediation


@pytest.mark.parametrize("detail, words", [
    ("Replay mismatch in PCR []; unreadable PCR [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 14].", "cannot be read"),                    # nothing differs
    ("PCR digest in quote does not match the supplied/replayed PCR values", "firmware bug"),                                  # the verifier's words for the same thing
    ("AK name mismatch", "shim")])                                                                                            # another mismatch: no firmware advice
def test_the_advice_for_a_log_follows_the_real_cause(detail, words):
    mb, _, _ = appraise(STOCK_ARGV + PROTECTED)
    c = {x.id: x for x in evaluate(mb, RuntimeState(**CLEAN_RUNTIME), WK, EvalContext(mode="local", log_bound=False, log_detail=detail))}
    assert c["MB-1"].status == FAIL and words in c["MB-1"].remediation, c["MB-1"].remediation


def test_a_firmware_agent_before_shim_is_explained():
    assert "Absolute/Computrace" in measured._R_PRESHIM and "FvFile" in measured._R_PRESHIM


# --- U1: a parameter that needs quotes ------------------------------------------------------------------------------------------------------

def test_a_quoted_laptop_workaround_is_named_with_the_right_command():
    _, c, v = appraise(STOCK_ARGV + PROTECTED + ["acpi_osi=Windows 2020"], "local")
    assert v["failing"] == ["MB-2", "K-6"]                                          # unchanged: no quotes on a protected line
    for i in ("MB-2", "K-6"):
        assert "acpi_osi=Windows 2020" in c[i].detail, c[i].detail
        assert "sudo rpm-ostree kargs --delete='acpi_osi=\"Windows 2020\"'" in c[i].remediation and "laptop" in c[i].remediation, (i, c[i].remediation)


def test_hostile_quotes_only_name_what_is_there():
    _, c, v = appraise(STOCK_ARGV + PROTECTED + ["x=a b;reboot"], "local")
    assert v["state"] == "not_met"
    for i in ("MB-2", "K-6"):
        cmd = c[i].remediation.split("Remove it with ", 1)[-1].split(", then", 1)[0]
        words = subprocess.run(["bash", "-c", "sudo() { printf '%s\\n' \"$@\"; }; reboot() { echo BAD; }; " + cmd], capture_output=True, text=True).stdout.splitlines()
        assert "BAD" not in words, (i, cmd)


# --- U4: words that do nothing --------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("word", ["iommu=on", "iommu=1", "iommu=nopt"])
def test_iommu_words_without_effect_pass(word):
    for mode in ("local", "remote"):
        _, c, v = appraise(STOCK_ARGV + PROTECTED + [word], mode)
        assert v["state"] == "met" and c["IO-1"].status == PASS, (word, mode, c["IO-1"].detail)
    _, c, v = appraise(lost("iommu.passthrough") + [word], "local")                # they do not replace TGOS's own parameter
    assert v["failing"] == ["IO-1"], v


# --- TLO-3: the restart is refused ------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("before", [None, "1"])
@pytest.mark.parametrize("action", ["general", "protected"])
def test_a_refused_restart_changes_nothing(system, monkeypatch, capsys, before, action):  # noqa: F811
    boot, sysroot, _ = system
    env = {"boot_success": "1"} | ({"next_entry": before} if before else {})
    md.write_grubenv(boot / "grub2" / "grubenv", env, remount=lambda p: p) if (boot / "grub2" / "grubenv").exists() else (boot / "grub2" / "grubenv").write_bytes(md.render_grubenv(env))
    monkeypatch.setattr(md.os, "geteuid", lambda: 0)

    def refuse(argv, **kw):
        if argv[:2] == ["sync", "-f"]:                              # each written file goes to the disk at once (D-176)
            return subprocess.CompletedProcess(argv, 0)
        assert argv == ["systemctl", "reboot"]
        raise subprocess.CalledProcessError(1, argv)
    monkeypatch.setattr(md.subprocess, "run", refuse)
    assert md.main([action, "--reboot", "--boot", str(boot), "--sysroot", str(sysroot)]) == 1
    err = capsys.readouterr().err
    assert "can't restart right now" in err and "Don't switch the PC off" in err and "try again" in err and "systemd-inhibit" in err and "returned non-zero" not in err, err
    assert interpret_mode(action, CommandResult(["pkexec"], 1, "", err)).why == "blocked"                            # the dashboard knows it by these words
    after = md.read_grubenv(boot / "grub2" / "grubenv")
    if action == "general":
        assert after == env and "Nothing was changed." in err, (after, err)
    else:
        assert "next_entry" not in after and "The next start is Protected Gaming Mode." in err and "Nothing was changed" not in err, (after, err)


def test_general_mode_that_was_selected_before_is_not_called_undone(system, monkeypatch, capsys):  # noqa: F811
    boot, sysroot, _ = system
    (boot / "grub2" / "grubenv").write_bytes(md.render_grubenv({"next_entry": "tgos-general-0"}))
    monkeypatch.setattr(md.os, "geteuid", lambda: 0)
    monkeypatch.setattr(md.subprocess, "run", lambda argv, **kw: (_ for _ in ()).throw(subprocess.CalledProcessError(1, argv)))
    assert md.main(["general", "--reboot", "--boot", str(boot), "--sysroot", str(sysroot)]) == 1
    err = capsys.readouterr().err
    assert "already selected before and stays selected" in err and "Nothing was changed" not in err, err
    assert interpret_mode("general", CommandResult(["pkexec"], 1, "", err)).why == "armed"


def test_a_failed_undo_says_that_general_mode_is_armed(system, monkeypatch, capsys):  # noqa: F811
    """/boot became read-only between the selection and the undo."""
    boot, sysroot, _ = system
    (boot / "grub2" / "grubenv").write_bytes(md.render_grubenv({}))
    real, calls = md.write_grubenv, []

    def write(path, env, remount):
        calls.append(dict(env))
        if len(calls) > 1:
            raise subprocess.CalledProcessError(32, ["mount", "-o", "remount,rw", str(boot)])
        return real(path, env, remount)
    monkeypatch.setattr(md, "write_grubenv", write)
    monkeypatch.setattr(md.os, "geteuid", lambda: 0)
    monkeypatch.setattr(md.subprocess, "run", lambda argv, **kw: (_ for _ in ()).throw(subprocess.CalledProcessError(1, argv)))
    assert md.main(["general", "--reboot", "--boot", str(boot), "--sysroot", str(sysroot)]) == 1
    err = capsys.readouterr().err
    assert "can't restart right now" in err and "General mode stays selected" in err and "sudo tgos mode protected" in err and "Nothing was changed" not in err and "returned non-zero" not in err, err
    assert interpret_mode("general", CommandResult(["pkexec"], 1, "", err)).why == "armed"


# --- ENV-1: a login shell that is not in /etc/shells --------------------------------------------------------------------------------------------

def test_every_pkexec_call_names_a_known_shell():
    """pkexec exits with 127 before it asks for the password if $SHELL is not in /etc/shells (Homebrew's zsh)."""
    just = [line.strip() for line in (FILES / JUST).read_text(encoding="utf-8").splitlines() if "pkexec " in line and not line.strip().startswith("#")]
    assert len(just) == 7 and all(line.startswith("SHELL=/usr/bin/bash ") for line in just), just            # 0.1.6: tgos-updates switches, or rolls back (HOLD-NOOP); 0.9: `hold` brings the accounts along before the load (D-496); the last one: tgos-mainboard-bus (D-237)
    app = (REPO / "src/tgos/dashboard/app.py").read_text(encoding="utf-8")
    assert "if argv[:1] == [act.PKEXEC]:" in app and 'launcher.setenv("SHELL", "/usr/bin/bash", True)' in app and "Gio.Subprocess.new(" not in app


# --- TLO-2, ENV-2: old pages and clock steps --------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("active, busy, age, again", [(True, False, 5, False), (True, False, 600, True), (True, False, -3600, True), (False, False, 600, False), (True, True, 600, False)])
def test_a_window_that_was_open_for_a_while_is_read_again(active, busy, age, again):
    assert dm.look_again(active, busy, 1000.0, 1000.0 + age) is again
    assert dm.look_again(active, busy, None, 1000.0) is False


def test_a_snapshot_from_the_future_is_stale():
    """The hardware clock was hours fast (local time read as UTC), the snapshot was taken, then NTP set the clock back."""
    st = status("tgos-0.1.2-protected")
    meta = st["meta"] if isinstance(st.get("meta"), dict) else st.setdefault("meta", {})
    meta["generated_at"] = NOW + 9 * 3600
    src = make(st, source="helper").source
    assert src.stale and "clock was set back" in src.stale_reason, (src.stale, src.stale_reason, src.age if hasattr(src, "age") else None)
    meta["generated_at"] = NOW - 30
    assert not make(st, source="helper").source.stale


# --- TLO-1: Bazzite's restart at the first start -------------------------------------------------------------------------------------------------

def test_the_installer_already_sets_what_bazzite_adds_at_the_first_start():
    text = (REPO / "image/installer/protected-kargs.ks").read_text(encoding="utf-8")
    assert 'BAZZITE_FIRST_START = ["bluetooth.disable_ertm=1"]' in text and "*missing, *extra]" in text
    assert "still = [k for k in want if k not in after]" in text                     # only TGOS's own parameters can fail an installation
    assert appraise(STOCK_ARGV + PROTECTED + ["bluetooth.disable_ertm=1"], "local")[2]["state"] == "met"


def test_names_used_here_exist():
    """This file also runs against old code, to prove that it finds the bugs: a missing helper must be a failure, not a surprise."""
    assert isinstance(md, types.ModuleType) and callable(without)
