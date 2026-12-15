"""Unit tests for the TGOS bench (host-side library, guest parsers, game matrix, update harness).

Run: PYTHONPATH=bench python3 -m pytest -q -p no:cacheprovider bench/tests/
"""
from __future__ import annotations

import copy
import datetime as dt
import json
import os
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

BENCH = Path(__file__).resolve().parent.parent
REPO = BENCH.parent
sys.path.insert(0, str(BENCH))
sys.path.insert(0, str(BENCH / "guest"))

from tgosbench import report, stats  # noqa: E402
from tgosbench.scan import scan_serial  # noqa: E402
import gen_game_matrix as ggm  # noqa: E402
import latency  # noqa: E402


# ------------------------------------------------------------------------------------------------ statistics
def test_summary_basic():
    s = stats.summary([10, 12, 14])
    assert s["n"] == 3 and s["mean"] == 12 and abs(s["sd"] - 2.0) < 1e-12 and abs(s["cv_pct"] - 100 * 2 / 12) < 1e-9


def test_t_distribution_against_known_values():
    # two-sided p for t=2.776, df=4 is 0.05 (t table); t=0 -> p=1
    assert abs(stats.t_two_sided_p(2.776445, 4) - 0.05) < 1e-4
    assert abs(stats.t_two_sided_p(0.0, 7) - 1.0) < 1e-12
    assert abs(stats.t_two_sided_p(12.7062, 1) - 0.05) < 1e-4


def test_welch_detects_clear_difference_and_ignores_noise():
    a = [100.0, 101.0, 99.0, 100.5]
    b = [90.0, 91.0, 89.5, 90.5]
    c = stats.compare(a, b, higher_is_better=True)
    assert c["delta_pct"] < -9 and c["p"] < 0.001 and c["verdict"] == "protected slower/worse"
    n = stats.compare([100, 110, 90], [101, 109, 92], higher_is_better=True)
    assert n["verdict"] == "no significant difference"


def test_compare_lower_is_better_sign():
    c = stats.compare([10, 10.1, 9.9], [12, 12.1, 11.9], higher_is_better=False)
    assert c["cost_pct"] > 0 and c["verdict"] == "protected slower/worse"


# ------------------------------------------------------------------------------------------------ scans/parsers
def test_serial_scan_flags_failures_and_strips_ansi():
    text = "\x1b[0;32m  OK  \x1b[0m Reached target Multi-User System.\nbench login: \n" \
           "[    5.1] DMAR: IOMMU enabled\n[FAILED] Failed to start foo.service\nKernel panic - not syncing: x\n"
    r = scan_serial(text)
    assert set(r["bad"]) == {"systemd_failed_unit", "kernel_panic"}
    assert r["info"]["login_prompt"] == 1 and r["info"]["dmar_enabled"] == 1 and r["info"]["multi_user_reached"] == 1


def test_serial_scan_clean_boot():
    assert scan_serial("Booting `Fedora'\nReached target Multi-User System.\nlogin:")["bad"] == {}


def test_frame_stats_percentiles_and_target():
    ft = [16.6] * 98 + [33.0, 50.0]   # 33.0 < 2 x median (33.2): only 50.0 is a stutter
    s = latency.frame_stats(ft, target_ms=1000 / 60)
    assert s["n"] == 100 and s["median_ms"] == 16.6 and s["max_ms"] == 50.0
    assert s["stutter_frames_gt_2x_median"] == 1
    assert s["within_1ms_of_target_pct"] == 98.0
    assert latency.frame_stats([1, 2])["error"] == "too few frames"


def test_bootinfo_kernel_scan_separates_expected_lockdown_messages():
    import bootinfo
    log = ("Lockdown: swapper/0: hibernation is restricted; see man kernel_lockdown.7\n"
           "DMAR: DRHD: handling fault status reg 2\n")
    assert set(bootinfo.scan_kernel_log(log)) == {"iommu_fault"}
    assert set(bootinfo.scan_kernel_log(log, bootinfo.KERNEL_INFO)) == {"lockdown_denied"}


# ------------------------------------------------------------------------------------------------ report
def test_report_renders_minimal_document_with_virtual_banner():
    doc = {"schema": "tgos-bench/1", "started": "x", "target": {"spec": "vm:t", "kind": "vm", "modes": ["general", "protected"]},
           "areas": {"sysinfo": {"initial": {"hardware_class": "VIRTUAL", "virtualization": "kvm"}},
                     "perf": {"runs": [
                         {"mode": m, "suite": {"tests": [{"test": "cpu.x", "unit": "ops/s", "value": v,
                                                          "higher_is_better": True, "ok": True}]}}
                         for m, v in (("general", 100), ("protected", 99), ("general", 101), ("protected", 100))]}}}
    md = report.render(doc)
    assert "VIRTUAL HARDWARE" in md and "| cpu.x | ops/s |" in md and "no significant difference" in md


# ------------------------------------------------------------------------------------------------ game matrix
def load_games():
    return ggm.load(REPO / "data/games/games.yaml")


def test_games_yaml_is_valid_and_has_coverage():
    doc = load_games()
    assert ggm.validate(doc) == []
    games = doc["games"]
    assert len(games) >= 25
    acs = {a for g in games for a in g["anti_cheat"]}
    for needed in ("easy-anti-cheat", "battleye", "ricochet", "vanguard", "faceit", "javelin", "gameguard", "xigncode"):
        assert needed in acs, needed
    # project rule (D-033): fully verified only with a whole match in a protected session, recorded on a physical PC. The first one is
    # Fortnite (E-122): every fully verified title has a PHYSICAL run in Protected Gaming Mode whose record is in its evidence list.
    verified = [g for g in games if g["status"] == "fully_verified"]
    assert {g["id"] for g in verified} == {"fortnite"}
    for g in verified:
        runs = [r for r in g.get("runs") or [] if r["where"].startswith("PHYSICAL") and "Protected Gaming Mode" in r["where"]]
        assert runs and {r["evidence"] for r in runs} & set(g["evidence"]), g["id"]


def test_dashboard_profile_contract():
    doc = load_games()
    assert doc["schema"] == "tgos-games/1"
    sys.path.insert(0, str(REPO / "src"))
    from tgos.policy.checks import VERDICT_CHECKS      # the matrix judges by the same checks as the verdict (D-009)
    assert doc["profiles"]["eac-linux-v2"]["checks"] == list(VERDICT_CHECKS)


@pytest.mark.parametrize("mutate,needle", [
    (lambda g: g.update(status="playable"), "status"),
    (lambda g: g.update(profile="nope"), "unknown profile"),
    (lambda g: g.update(status="fully_verified"), "fully_verified needs an evidence"),
    (lambda g: g.update(status="fully_verified", evidence=["evidence/physical/no-such-match.md"]), "fully_verified needs an evidence"),
    (lambda g: g.update(blocker=""), "blocker text required"),
    (lambda g: g.update(sources=["evidence/x"]), "http(s) source"),
    (lambda g: g.update(last_reviewed="yesterday"), "last_reviewed"),
    (lambda g: g.pop("publisher"), "missing publisher"),
    (lambda g: g.update(runs=[{"date": "2026-12-11", "where": "PHYSICAL", "result": "x", "evidence": "README.md"}]), "a run needs"),
    (lambda g: g["runs"][0].update(where="on a PC"), "a run needs"),
    (lambda g: g["runs"][0].update(result=" "), "a run needs"),
    (lambda g: g["runs"][0].update(evidence="evidence/physical/no-such-file.md"), "a run needs"),
    (lambda g: g.update(runs=["yesterday"]), "a run needs"),
    (lambda g: g.update(reports=[{"date": "2026-12-15", "by": "x", "result": "x", "evidence": "README.md"}]), "a report needs"),
    (lambda g: g["reports"][0].update(by=" "), "a report needs"),
    (lambda g: g["reports"][0].update(result=""), "a report needs"),
    (lambda g: g["reports"][0].update(evidence="evidence/owner-reports/no-such-file.md"), "a report needs"),
    (lambda g: g.update(reports=["he said so"]), "a report needs"),
    (lambda g: g["reports"][0].update(evidence="README.md"), "a report needs"),
    (lambda g: g["reports"][0].update(evidence="../../../etc/hostname"), "a report needs"),
    (lambda g: g.update(reports=5), "reports must be a list"),
    # trust_signals (E-107): what a publisher said about Secure Boot, a TPM or attestation, with its source
    (lambda g: g.update(trust_signals=[]), "trust_signals must be a non-empty list"),
    (lambda g: g.update(trust_signals="Secure Boot"), "trust_signals must be a non-empty list"),
    (lambda g: g["trust_signals"][0].update(kind="wanted"), "a trust_signals entry needs"),
    (lambda g: g["trust_signals"][0].update(kind=["required_on_linux"]), "a trust_signals entry needs"),
    (lambda g: g["trust_signals"][0].update(signals=[["tpm"]]), "a trust_signals entry needs"),
    (lambda g: g["trust_signals"][0].update(signals=["hvci"]), "a trust_signals entry needs"),
    (lambda g: g["trust_signals"][0].update(signals=[]), "a trust_signals entry needs"),
    (lambda g: g["trust_signals"][0].update(signals="tpm"), "a trust_signals entry needs"),
    (lambda g: g["trust_signals"][0].update(signals=["tpm", "tpm"]), "a trust_signals entry needs"),
    (lambda g: g["trust_signals"][0].update(said=" "), "a trust_signals entry needs"),
    (lambda g: g["trust_signals"][0].pop("by"), "a trust_signals entry needs"),
    (lambda g: g["trust_signals"][0].update(date="2026"), "a trust_signals entry needs"),
    (lambda g: g["trust_signals"][0].update(source="evidence/sources/x.md"), "a trust_signals entry needs"),
    (lambda g: g.update(trust_signals=["Epic said so"]), "a trust_signals entry needs"),
    (lambda g: g["trust_signals"][0].update(rows=["EAC-99"]), "trust_signals rows must be rows"),
    (lambda g: g["trust_signals"][0].update(rows="EAC-2"), "trust_signals rows must be rows"),
    (lambda g: g["trust_signals"][0].update(rows=[["EAC-2"]]), "trust_signals rows must be rows"),
    (lambda g: g.update(profile=None), "required_on_linux needs the profile"),
])
def test_validation_rejects_bad_entries(mutate, needle):
    doc = load_games()
    bad = copy.deepcopy(doc)
    g = bad["games"][0]                       # Fortnite: it has runs and reports; judged here as a title that is not fully verified
    g["status"] = "platform_requirements_satisfied"
    g.pop("evidence", None)
    mutate(g)
    errs = ggm.validate(bad)
    assert any(needle in e for e in errs), errs


def test_runs_are_shown_and_do_not_change_the_status():
    doc = load_games()
    ran = [g for g in doc["games"] if g.get("runs")]
    assert {g["id"] for g in ran} >= {"goose-goose-duck", "unturned", "fortnite"}
    # a run alone never makes a title fully verified: only an evidence list that holds the record of a whole match does
    assert all(g["status"] != "fully_verified" or {r["evidence"] for r in g["runs"]} & set(g.get("evidence") or []) for g in ran)
    md = ggm.render(doc, None, "data/games/games.yaml")
    table = md[md.index("## Run on TGOS"):md.index("## Requirement profiles")]
    for g in ran:
        for r in g["runs"]:
            assert f"| {r['date']} | {g['title']} (" in table and r["evidence"] in table
    bare = copy.deepcopy(doc)
    for g in bare["games"]:
        g.pop("runs", None)
    assert "## Run on TGOS" not in ggm.render(bare, None, "data/games/games.yaml")


def test_reports_are_shown_apart_and_change_nothing():
    """The owner's word that Fortnite plays on TGOS (2026-12-15) has no record of a run: it must neither count as a run nor change a status."""
    doc = load_games()
    told = [g for g in doc["games"] if g.get("reports")]
    assert "fortnite" in {g["id"] for g in told}
    # the report itself counts for nothing: a fully verified title has runs, and the report's file is not in its evidence list
    assert all(g["status"] != "fully_verified" or (g.get("runs") and not {r["evidence"] for r in g["reports"]} & set(g.get("evidence") or []))
               for g in told)
    md = ggm.render(doc, None, "data/games/games.yaml")
    section = md[md.index("## Reported, not recorded"):md.index("## Requirement profiles")]
    for g in told:
        for r in g["reports"]:
            assert f"| {r['date']} | {g['title']} (" in section and r["evidence"] in section
    assert "(#reported-not-recorded)" in md
    bare = copy.deepcopy(doc)
    for g in bare["games"]:
        g.pop("reports", None)
    md_bare = ggm.render(bare, None, "data/games/games.yaml")
    assert "## Reported, not recorded" not in md_bare and "reported-not-recorded" not in md_bare
    # Whatever a report adds is its own section and one sentence of the header. Take both out and nothing else may differ:
    # no row in "Run on TGOS", no count, no status, no blocker text of another title.
    without = md.replace(section, "").replace("What people reported without a record of the run ([below](#reported-not-recorded)) counts for nothing here. ", "")
    assert without == md_bare


def test_trust_signals_are_shown_apart_and_change_nothing():
    """E-107: what publishers said about Secure Boot, a TPM or attestation is listed in its own section. Like a report, a
    statement adds that section and one sentence of the header, and changes no count, status or blocker."""
    doc = load_games()
    named = {g["id"]: g for g in doc["games"] if g.get("trust_signals")}
    # the three titles whose publishers said that Linux cannot prove the PC's state (requirements-matrix.md VAN-1 and EA-2)
    said_missing = {i for i, g in named.items() if any(t["kind"] == "said_missing_on_linux" for t in g["trust_signals"])}
    assert said_missing == {"valorant", "league-of-legends", "apex-legends"}
    assert {"battlefield-6", "call-of-duty-black-ops-7", "counter-strike-2-faceit", "delta-force"} <= set(named)
    # every row named exists in the requirements matrix, and only a title with a Linux path can have a Linux requirement
    rows = ggm.requirement_rows()
    assert rows and all(r in rows for g in named.values() for t in g["trust_signals"] for r in t.get("rows") or [])
    assert all(g["profile"] for g in named.values() for t in g["trust_signals"] if t["kind"] == "required_on_linux")
    md = ggm.render(doc, None, "data/games/games.yaml")
    head = "## Where a publisher names Secure Boot, TPM or attestation"
    section = md[md.index(head):md.index("## Blockers and sources")]
    for g in named.values():
        for t in g["trust_signals"]:
            assert f"| {g['title']} | {ggm.STATUSES[g['status']][0]} | {ggm.TRUST_KINDS[t['kind']][0]} |" in section
            assert f"]({t['source']}) |" in section and f"{t['date']}]" in section
    sentence = ggm.trust_sentence(doc["games"])
    assert sentence.startswith(f"For {len(named)} titles ") and "for 3 of them" in sentence and sentence in md
    assert "attestation" in named["apex-legends"]["trust_signals"][0]["said"]   # EA never named it: the entry says the reading is ours
    bare = copy.deepcopy(doc)
    for g in bare["games"]:
        g.pop("trust_signals", None)
    md_bare = ggm.render(bare, None, "data/games/games.yaml")
    assert head not in md_bare and "where-a-publisher-names" not in md_bare
    assert md.replace(section, "").replace(sentence, "") == md_bare


def test_tgos_games_names_the_kinds_and_signals_as_the_matrix_does():
    """`tgos games` and the dashboard (src/tgos/games.py) show trust_signals with the matrix's labels (D-096)."""
    sys.path.insert(0, str(REPO / "src"))
    from tgos import games as G
    assert G.TRUST_KINDS == {k: v[0] for k, v in ggm.TRUST_KINDS.items()}
    assert G.TRUST_SIGNALS == dict(ggm.TRUST_SIGNALS)


def test_blocked_titles_have_no_linux_profile():
    doc = load_games()
    bad = copy.deepcopy(doc)
    g = next(x for x in bad["games"] if x["status"] == "blocked_proprietary_os_dependency")
    g["profile"] = "eac-linux-v2"
    assert any("profile must be null" in e for e in ggm.validate(bad))


def test_generated_markdown_is_current():
    r = subprocess.run([sys.executable, str(BENCH / "gen_game_matrix.py"), "--check"], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


# ------------------------------------------------------------------------------------------------ update harness
def stub_env(tmp_path: Path, bootc_json: dict | None, cmdline: str, kargs: list[str]) -> dict:
    """PATH with stub `bootc`, `tgos`, `grub2-editenv`, `sudo` plus a fake root for the collector."""
    b = tmp_path / "bin"
    b.mkdir()
    (b / "bootc").write_text("#!/bin/sh\n" + (f"cat <<'EOF'\n{json.dumps(bootc_json)}\nEOF\n" if bootc_json else "exit 1\n"))
    (b / "tgos").write_text("#!/bin/sh\necho '{\"current\": \"protected\"}'\n")
    (b / "grub2-editenv").write_text("#!/bin/sh\necho saved_entry=x\n")
    (b / "sudo").write_text("#!/bin/sh\n[ \"$1\" = -n ] && shift\nexec \"$@\"\n")
    for f in b.iterdir():
        f.chmod(0o755)
    return {"PATH": f"{b}:{os.environ['PATH']}"}


def run_update(tmp_path, env, collect_patch):
    script = (BENCH / "update_reliability.sh").read_text()
    # point the collector at fake files instead of the real /proc and /usr/lib/bootc
    script = script.replace('open("/proc/cmdline")', f'open("{collect_patch["cmdline"]}")')
    script = script.replace('os.path.exists("/run/ostree-booted")', f'os.path.exists("{collect_patch["ostree"]}")')
    script = script.replace('glob.glob("/usr/lib/bootc/kargs.d/*.toml")', f'glob.glob("{collect_patch["kargsd"]}/*.toml")')
    script = script.replace('("/boot/grub2/custom.cfg", "/boot/efi/EFI/fedora/custom.cfg")', f'("{collect_patch["cfg"]}",)')
    p = tmp_path / "update_reliability.sh"
    p.write_text(script)
    return subprocess.run(["bash", str(p), "--local", "--dry-run", "--json"], capture_output=True, text=True,
                          env={**os.environ, **env}, timeout=120)


@pytest.mark.skipif(sys.platform == "win32", reason="bash harness")
def test_update_harness_not_applicable_on_classic_system(tmp_path):
    env = stub_env(tmp_path, None, "", [])
    (tmp_path / "cmdline").write_text("root=x\n")
    r = run_update(tmp_path, env, {"cmdline": tmp_path / "cmdline", "ostree": tmp_path / "nope", "kargsd": tmp_path,
                                   "cfg": tmp_path / "custom.cfg"})
    assert r.returncode == 3, r.stderr
    assert json.loads(r.stdout)["status"] == "not_applicable"


OST = "ostree=/ostree/boot.1/default/5a1e/0"
GEN0 = ("### BEGIN TGOS GENERAL MODE ENTRIES (managed by 'tgos bootentries regenerate' - do not edit this block) ###\n"
        "menuentry 'Bazzite 45 (ostree:0) - General (developer) mode' --id tgos-general-0 --unrestricted {\n"
        "\tinsmod gzio\n\tlinux ($root)/ostree/default-5a1e/vmlinuz root=UUID=x rw {ost} tgos.mode=general\n}\n"
        "### END TGOS GENERAL MODE ENTRIES ###\n")


@pytest.mark.skipif(sys.platform == "win32", reason="bash harness")
@pytest.mark.parametrize("cmdline,cfg_ost,expect_rc,expect_status,problem", [
    (f"root=x {OST} lockdown=integrity module.sig_enforce=1 tgos.mode=protected", OST, 0, "dry_run", None),
    (f"root=x {OST} lockdown=integrity tgos.mode=protected", OST, 1, "dry_run_problems", "protected kargs missing"),
    # General entries generated for another deployment (stale after an update/rollback)
    (f"root=x {OST} lockdown=integrity module.sig_enforce=1 tgos.mode=protected",
     "ostree=/ostree/boot.0/default/01d0/0", 1, "dry_run_problems", "General entries stale"),
])
def test_update_harness_dry_run_checks_protected_kargs(tmp_path, cmdline, cfg_ost, expect_rc, expect_status, problem):
    bootc = {"status": {"booted": {"image": {"image": {"image": "localhost/tgos:dev"}, "imageDigest": "sha256:aaa"},
                                   "ostree": {"checksum": "c0ffee"}}, "staged": None, "rollback": None}}
    env = stub_env(tmp_path, bootc, cmdline, [])
    (tmp_path / "cmdline").write_text(cmdline + "\n")
    (tmp_path / "ostree-booted").write_text("")
    kd = tmp_path / "kargs.d"
    kd.mkdir()
    (kd / "10-tgos-protected.toml").write_text('kargs = [\n  "lockdown=integrity",\n  "module.sig_enforce=1",\n'
                                               '  "tgos.mode=protected",\n]\n')
    (tmp_path / "custom.cfg").write_text("menuentry 'unrelated' --id other {\n\tlinux /x\n}\n"
                                         + GEN0.replace("{ost}", cfg_ost))
    r = run_update(tmp_path, env, {"cmdline": tmp_path / "cmdline", "ostree": tmp_path / "ostree-booted", "kargsd": kd,
                                   "cfg": tmp_path / "custom.cfg"})
    assert r.returncode == expect_rc, r.stderr
    out = json.loads(r.stdout)
    assert out["status"] == expect_status
    ev = out["events"][0]
    assert ev["check"] == "preflight" and ev["state"]["general_entries"] == ["tgos-general-0"]
    assert ev["state"]["general0_matches_booted"] is (cfg_ost == OST)
    if problem:
        assert any(problem in w for w in ev["problems"]), ev["problems"]


# ------------------------------------------------------------------------------------------------ run integrity
def test_bench_files_have_lf_line_endings_and_tarball_normalizes(tmp_path, monkeypatch):
    """A CRLF mode.sh once made every 'protected' boot of a full run a general boot (lab finding M7)."""
    from tgosbench import targets
    crlf = [str(p.relative_to(REPO)) for p in targets.pushed_files() + list((BENCH / "tgosbench").glob("*.py"))
            + [BENCH / "run.py", BENCH / "gen_game_matrix.py"]
            if p.suffix in targets.TEXT_SUFFIXES and b"\r\n" in p.read_bytes()]
    assert crlf == [], crlf
    fake = tmp_path / "bench" / "guest"
    fake.mkdir(parents=True)
    (fake / "x.sh").write_bytes(b"#!/bin/bash\r\nset -euo pipefail\r\n")
    monkeypatch.setattr(targets, "REPO", tmp_path)
    import io
    import tarfile
    with tarfile.open(fileobj=io.BytesIO(targets.bench_tarball())) as tf:
        data = tf.extractfile("bench/guest/x.sh").read()
        assert data == b"#!/bin/bash\nset -euo pipefail\n" and tf.getmember("bench/guest/x.sh").mode == 0o755


class FakeTarget:
    """Boots whatever `booted` says, regardless of the requested mode (simulates a selection that does not stick)."""
    kind, name, can_reboot, has_serial = "vm", "fake", True, False

    def __init__(self, booted, select_rc=0):
        self.booted, self.select_rc, self.calls = list(booted), select_rc, []
        self.mode = "general"

    def sh(self, cmd, timeout=600, sudo=False, input=None):
        self.calls.append(cmd)
        if "mode.sh next" in cmd:
            return {"rc": self.select_rc, "out": "", "err": "set: pipefail\r: invalid option name" if self.select_rc else ""}
        if "mode.sh current" in cmd:
            return {"rc": 0, "out": self.mode + "\n", "err": ""}
        return {"rc": 0, "out": "", "err": ""}

    def reboot(self):
        self.mode = self.booted.pop(0) if self.booted else self.mode
        return {"ok": True, "ssh_up_after_s": 1.0}

    def serial_offset(self):
        return 0


def make_bench(tmp_path, target):
    import argparse
    import run as runmod
    b = runmod.Bench.__new__(runmod.Bench)
    b.t, b.out = target, tmp_path
    b.a = argparse.Namespace(modes="protected,general", quick=True)
    b.doc = {"areas": {}, "target": {}}
    return runmod, b


def test_ensure_mode_verifies_the_measured_mode(tmp_path):
    runmod, b = make_bench(tmp_path, FakeTarget(["general", "protected"]))
    rec = b.ensure_mode("protected", fresh=True)     # first boot wrong, retried, second boot right
    assert rec["mode_ok"] and rec["earlier_wrong_mode_boots"][0]["mode_got"] == "general"
    runmod, b = make_bench(tmp_path, FakeTarget(["general", "general"]))
    with pytest.raises(runmod.WrongModeError):
        b.ensure_mode("protected", fresh=True)


def test_failed_mode_selection_aborts_instead_of_rebooting(tmp_path):
    t = FakeTarget(["general"], select_rc=2)
    runmod, b = make_bench(tmp_path, t)
    with pytest.raises(runmod.HarnessError):
        b.ensure_mode("protected", fresh=True)
    assert t.booted == ["general"]                   # never rebooted


def test_report_excludes_wrong_mode_measurements():
    def suite(mode, v):
        return {"boot": {"mode": mode}, "tests": [{"test": "cpu.x", "unit": "ops/s", "value": v,
                                                   "higher_is_better": True, "ok": True}]}
    doc = {"schema": "tgos-bench/1", "target": {"spec": "vm:t", "kind": "vm"},
           "areas": {"perf": {"runs": [{"run": 1, "mode": "protected", "suite": suite("general", 100)},
                                       {"run": 1, "mode": "general", "suite": suite("general", 101)},
                                       {"run": 2, "mode": "protected", "suite": suite("protected", 90)}]},
                     "graphics": {"protected": {"boot": {"mode": "general"}, "label": "x", "vulkan": {"ok": True}},
                                  "general": {"boot": {"mode": "general"}, "label": "y", "vulkan": {"ok": True}}}}}
    md = report.render(doc)
    assert "run 1 protected: EXCLUDED - measured in general mode" in md
    assert "| cpu.x | ops/s | 101.0 (n=1) | 90.0 (n=1) |" in md
    assert "**protected: INVALID - measured in general mode**" in md and "**general** - y" in md
    assert "**protected** - x" not in md


@pytest.mark.skipif(sys.platform == "win32", reason="bash helper")
@pytest.mark.parametrize("cmdline,want", [
    ("BOOT_IMAGE=/vmlinuz root=UUID=x ro", "general"),            # lab prototype general entry: no marker
    ("root=x lockdown=integrity tgos.mode=protected", "protected"),
    ("root=x tgos.mode=diag-protected-lazy", "diag-protected-lazy"),
    ("root=x tgos.mode=protected tgos.mode=general", "general"),  # last one wins (like src/tgos/mode.py)
])
def test_mode_sh_current(tmp_path, cmdline, want):
    (tmp_path / "cmdline").write_text(cmdline + "\n")
    r = subprocess.run(["bash", str(BENCH / "guest" / "mode.sh"), "current"], capture_output=True, text=True,
                       env={**os.environ, "TGOS_BENCH_CMDLINE": str(tmp_path / "cmdline")}, timeout=30)
    assert r.returncode == 0 and r.stdout.strip() == want, (r.returncode, r.stdout, r.stderr)


def test_the_banner_names_the_fully_verified_titles_and_says_so_when_there_are_none():
    doc = load_games()
    md = ggm.render(doc, None, "data/games/games.yaml")
    assert "> **1 title fully verified: Fortnite.**" in md and "Nothing here is fully verified" not in md
    none = copy.deepcopy(doc)
    for g in none["games"]:
        if g["status"] == "fully_verified":
            g["status"] = "platform_requirements_satisfied"
    md = ggm.render(none, None, "data/games/games.yaml")
    assert "> **Nothing here is fully verified.** No title has a recorded whole match on TGOS." in md and "fully verified:" not in md
