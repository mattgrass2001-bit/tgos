"""Unit tests for the TGOS bench (host-side library, guest parsers, game matrix, update harness).

Run: PYTHONPATH=bench python3 -m pytest -q -p no:cacheprovider bench/tests/
"""
from __future__ import annotations

import copy
import datetime as dt
import itertools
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
import steam_news as sn  # noqa: E402
import valve_compat as vc  # noqa: E402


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
    (lambda g: g["reports"][0].update(evidence="evidence/first-hand-reports/no-such-file.md"), "a report needs"),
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
    """The first-hand report that Fortnite plays on TGOS (2026-12-15) has no record of a run: it must neither count as a run nor change a status."""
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


# ------------------------------------------------------------------------------------------------ Valve's reports and SteamOS-only titles
def valve_report(appid=1, steamos="playable", deck="verified", tokens=(), fetched="2026-12-22T00:00:00+00:00"):
    return {"fetched_utc": fetched, "summary": {"appid": appid, "name": "x", "steamos": {"category": steamos, "tokens": list(tokens)},
                                                "deck": {"category": deck, "tokens": []}, "machine": {"category": deck, "tokens": []}}}


def listed(**kw):
    return {"id": "x", "steam_appid": 1, "status": "platform_requirements_satisfied", "valve": {"steamos": "playable", "deck": "verified"}, **kw}


def newest(**kw):
    r = valve_report(**kw)
    return {1: {"path": "evidence/x/valve/valve-1.json", "fetched": r["fetched_utc"], "summary": r["summary"]}}


def test_every_steam_title_repeats_its_newest_saved_valve_report():
    raw = ggm.raw_reports()
    games = [g for g in load_games()["games"] if g.get("steam_appid")]
    assert len(games) > 100 and all(ggm.validate_valve(g, g["id"], raw) == [] for g in games)


@pytest.mark.parametrize("game, report, needle", [
    (listed(), {"deck": "playable"}, "valve.deck is 'verified'"),
    (listed(), {"steamos": "unsupported", "tokens": ["UnsupportedAntiCheat_Other"]}, "valve.token is None"),
    (listed(valve={"steamos": "unsupported", "deck": "verified"}), {"steamos": "unsupported"}, "rates it unsupported on SteamOS (D-151)"),
    (listed(valve={"steamos": "unknown", "deck": "verified"}), {"steamos": "unknown"}, "rates it unknown on SteamOS (D-151)"),
    (listed(steam_appid=2), {}, "no saved Valve report for app 2"),
    (listed(valve={"steamos": "playable", "deck": "verified", "token": "SteamOSDoesNotSupport"}), {}, "valve.token is 'SteamOSDoesNotSupport'"),
    (listed(steam_appid=[1]), {}, "steam_appid must be"), (listed(steam_appid=0), {}, "steam_appid must be"), (listed(valve=["playable"]), {}, "valve a mapping"),
    # a title on Steam cannot leave the comparison by losing its number or taking another title's
    (listed(steam_appid=None, valve=None, sources=["https://store.steampowered.com/app/1/"]), {}, "the sources name Steam app 1, steam_appid is None"),
    (listed(sources=["https://store.steampowered.com/saleaction/ajaxgetdeckappcompatibilityreport?nAppID=22&l=english"]), {}, "name Steam app 22, steam_appid is 1"),
])
def test_a_rating_that_changed_is_named(game, report, needle):
    assert ggm.validate_valve(listed(), "x", newest()) == []
    errs = ggm.validate_valve(game, "x", newest(**report))
    assert any(needle in e for e in errs), errs
    # an entry that claims no path is not held to a rating of Playable
    assert ggm.validate_valve(listed(status="not_tested", valve={"steamos": "unknown", "deck": "unknown"}), "x", newest(steamos="unknown", deck="unknown")) == []


def test_the_report_fetched_last_counts_whatever_folder_it_is_in(tmp_path):
    for folder, fetched, deck in (("zz-old/valve", "2026-12-01T10:00:00+00:00", "verified"), ("M7/sources/valve", "2026-12-20T10:00:00+00:00", "playable"),
                                  ("aa/valve", "2026-12-19T10:00:00+00:00", "unsupported")):
        d = tmp_path / "evidence" / folder
        d.mkdir(parents=True)
        (d / "valve-1.json").write_text(json.dumps(valve_report(fetched=fetched, deck=deck)))
    r = ggm.raw_reports(tmp_path)[1]
    assert r["summary"]["deck"]["category"] == "playable" and r["path"] == "evidence/M7/sources/valve/valve-1.json"
    (tmp_path / "evidence/aa/valve/valve-2.json").write_text("{}")
    with pytest.raises(SystemExit, match="valve-2.json: not a report"):
        ggm.raw_reports(tmp_path)


def test_steamos_only_titles_are_pending_and_have_their_own_section():
    doc = load_games()
    only = [g for g in doc["games"] if g.get("steamos_only")]
    assert {g["id"] for g in only} == {"mecha-break", "infinity-nikki", "wuthering-waves", "neverness-to-everness"}
    md = ggm.render(doc, None, "x")
    section = md.split("## Only on Valve's SteamOS")[1].split("\n## ")[0]
    assert all(f"| {g['title']} |" in section and g["steamos_only"]["source"] in section for g in only)
    assert "TGOS does not ship, set or recommend that" in section and md.count("** (SteamOS only) |") == len(only)
    bare = {**doc, "games": [g for g in doc["games"] if not g.get("steamos_only")]}
    assert "## Only on Valve's SteamOS" not in ggm.render(bare, None, "x")
    good = only[0]
    assert ggm.validate_steamos_only(good, "x") == []
    for change in ({"status": "platform_requirements_satisfied"}, {"profile": None}, {"steamos_only": {}}, {"steamos_only": "yes"},
                   *({"steamos_only": {**good["steamos_only"], k: v}} for k, v in (("seen", ""), ("by", None), ("date", "2026"), ("source", "gol"), ("source", "https://"),
                                                                                 ("source", "https://x.org/a b"), ("source", "https://x.org/a|b")))):
        assert ggm.validate_steamos_only({**good, **change}, "x"), change


@pytest.mark.parametrize("title, change, needle", [
    ("elden-ring", {"valve": {"steamos": "verified", "deck": "verified"}}, "valve.steamos is 'verified'"),
    ("mecha-break", {"steamos_only": {}}, "steamos_only needs"),
    ("elden-ring", {"steamos_onyl": {}}, "unknown field 'steamos_onyl'"),
    ("elden-ring", {"aliases": "ER"}, "aliases must be a non-empty list"), ("elden-ring", {"aliases": [2]}, "aliases must be a non-empty list"),
    ("elden-ring", {"aliases": ["cs2"]}, "the alias "),
])
def test_the_whole_list_is_refused_for_one_wrong_field(title, change, needle):
    """The checks above run from validate(), which the generator and its --check run."""
    doc = load_games()
    assert ggm.validate(doc) == []
    doc["games"] = [{**g, **change} if g["id"] == title else g for g in doc["games"]]
    errs = ggm.validate(doc)
    assert len(errs) == 1 and needle in errs[0], errs


def test_valve_compat_takes_the_lists_app_ids_and_its_own(tmp_path, monkeypatch, capsys):
    (tmp_path / "games.yaml").write_text("games: [{id: a, steam_appid: 11}, {id: b}, {id: c, steam_appid: 12}]\n")
    monkeypatch.setattr(vc, "fetch", lambda url: {"results": {"steamos_resolved_category": 2}} if "compatibility" in url else {})
    monkeypatch.setattr(vc, "anticheat_disclosure", lambda appid: [])
    monkeypatch.setattr(vc.time, "sleep", lambda s: None)
    monkeypatch.setattr(sys, "argv", ["valve_compat.py", "--out", str(tmp_path / "out"), "--games", str(tmp_path / "games.yaml"), "13", "11"])
    assert vc.main() == 0
    assert sorted(p.name for p in (tmp_path / "out").iterdir()) == ["valve-11.json", "valve-12.json", "valve-13.json"]
    monkeypatch.setattr(sys, "argv", ["valve_compat.py", "--out", str(tmp_path / "out")])
    with pytest.raises(SystemExit) as e:
        vc.main()
    assert e.value.code == 2 and "name app ids or --games" in capsys.readouterr().err


# ------------------------------------------------------------------------------------------------ Steam announcements
def item(contents, gid="7", title="Update", day="2026-12-09"):
    stamp = int(dt.datetime.fromisoformat(day + "T23:30:00+00:00").timestamp())
    return {"gid": gid, "title": title, "date": stamp, "url": f"https://example.org/{gid}", "contents": contents}


def test_announcements_are_read_without_steams_markup():
    text = ('[p]We\u2019re moving to [b]Easy Anti-Cheat[/b] , [url="https://x.org/a"]today[/url].[/p][list][*]One[/*][/list] [Warzone] '
            '[img src="{STEAM_CLAN_IMAGE}/1/a.jpg"][/img][p]Proton is supported.[/p] {STEAM_CLAN_IMAGE}/2/b.png &amp; more<br>end')
    assert sn.plain(text) == "We're moving to Easy Anti-Cheat, today. One [Warzone] Proton is supported. & more end"


def test_scan_finds_the_words_and_stops_at_the_day():
    items = [item("Bug fixes.", "1"), item("[b]Linux[/b] is not supported", "2", day="2026-12-08"), item("Steam Deck", "3", day="2026-11-30")]
    assert [h["gid"] for h in sn.scan(items)] == ["2", "3"]
    assert [(h["gid"], h["date"]) for h in sn.scan(items, since=dt.date(2026, 12, 8))] == [("2", "2026-12-08")]
    assert [h["gid"] for h in sn.scan(items, "bug")] == ["1"]
    long = item("linux " + "x " * 500 + "linux linux", "4")
    assert sn.scan([long])[0]["matches"] == 2 and len(sn.scan([long])[0]["context"][0]) < 250


@pytest.mark.parametrize("change, needle", [
    ({}, None), ({"quotes": ["Linux is supported"]}, "not in the announcement"), ({"quotes": []}, "quotes nothing"), ({"quotes": [" "]}, "not in"),
    ({"date": "2026-12-10"}, "dated 2026-12-09"), ({"title": "Other"}, "titled 'Update'"), ({"gid": "8"}, "no such announcement")])
def test_a_quote_must_stand_in_its_announcement(change, needle):
    q = {"appid": 5, "gid": "7", "title": "Update", "date": "2026-12-09", "url": "u", "quotes": ["Linux isn't supported"], **change}
    errs = sn.check_quotes([q], {5: [item("[p]Linux isn\u2019t [i]supported[/i][/p]")]})
    assert (errs == []) if needle is None else (len(errs) == 1 and needle in errs[0]), errs


GOOD_QUOTE = {"appid": 5, "gid": "7", "title": "Update", "date": "2026-12-09", "url": "https://example.org/7", "quotes": ["Linux isn't supported"]}


@pytest.mark.parametrize("record, needle", [
    ([GOOD_QUOTE], None), ([], "non-empty list"), ({}, "non-empty list"), (["x"], "announcement 1"), ([{**GOOD_QUOTE, "quotes": "Linux isn't"}], "quotes must be"),
    ([{**GOOD_QUOTE, "quotes": ["L"]}], "quotes must be"), ([{**GOOD_QUOTE, "quotes": []}], "quotes must be"), ([{**GOOD_QUOTE, "url": "https://example.org/8"}], "ends with the gid"),
    ([{**GOOD_QUOTE, "appid": None}], "needs appid"), ([{**GOOD_QUOTE, "date": "Dec 9"}], "date must be")])
def test_a_record_that_says_nothing_does_not_pass_as_checked(record, needle):
    errs = sn.record_problems(record)
    assert (errs == []) if needle is None else (errs and needle in errs[0]), errs


def test_steam_news_exit_codes_and_the_day_it_asks_for(tmp_path, monkeypatch, capsys):
    asked = []

    def fake(appid, count=sn.COUNT, until=None):
        asked.append((appid, until))
        return [item("[p]Linux isn't supported[/p]\x1b[31m linux", title="Update")]
    monkeypatch.setattr(sn, "fetch", fake)
    p = tmp_path / "q.json"

    def check(record):
        p.write_text(record if isinstance(record, str) else json.dumps(record))
        return sn.main(["check", str(p)])
    assert check([GOOD_QUOTE]) == 0 and asked == [(5, dt.date(2026, 12, 9))]
    assert capsys.readouterr().out == "OK: 1 quotes stand in 1 announcements\n"
    assert check([{**GOOD_QUOTE, "quotes": ["Linux is supported\x1b[31m"]}]) == 1 and check([]) == 1
    cap = capsys.readouterr()
    assert "not in the announcement" in cap.err and "OK" not in cap.out and "\x1b" not in cap.err
    assert sn.main(["scan", "5"]) == 0
    out = capsys.readouterr().out
    assert "Linux isn't supported" in out and "\x1b" not in out
    for bad in (lambda: check("{"), lambda: sn.main(["check", str(tmp_path / "none")]), lambda: sn.main(["scan", "5", "--match", "("]), lambda: sn.main(["scan"])):
        with pytest.raises(SystemExit) as e:
            bad()
        assert e.value.code == 2


def test_an_old_announcement_is_asked_for_by_its_day(monkeypatch):
    urls = []

    class Answer:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self): return b'{"appnews": {"newsitems": [{"gid": "1"}, "x"]}}'
    monkeypatch.setattr(sn.urllib.request, "urlopen", lambda req, timeout: urls.append(req.full_url) or Answer())
    assert sn.fetch(5) == [{"gid": "1"}] and "enddate" not in urls[0]
    sn.fetch(5, until=dt.date(2026, 12, 9))
    assert urls[1].endswith("&enddate=1796860800")            # 2026-12-10 00:00 UTC: the whole day counts


def test_what_a_player_is_told_besides_the_status_names_its_source():
    """`notes`, `proton` and `offline_play` (KI-575, D-482): each is checked, and each stands in the matrix with who said it."""
    doc = load_games()
    section = ggm.render(doc, None, "x").split("## What else a player is told")[1].split("\n## ")[0]
    told = [g for g in doc["games"] if g.get("notes") or g.get("proton") or g.get("offline_play")]
    assert {"fortnite", "dead-by-daylight", "gta-online", "gta-v-legacy", "the-finals", "the-crew-motorfest"} <= {g["id"] for g in told}
    for g in told:
        assert ggm.validate_notes(g, "x") == [] and f"| {g['title']} |" in section
        assert all(n["say"] in section and n["source"] in section for n in g.get("notes") or []) and (not g.get("proton") or g["proton"]["source"] in section)
        assert not g.get("offline_play") or any("rockstargames.com" in s for s in g["sources"]), g["id"]            # the publisher's own word, so far
    note, by = {"say": "Epic doesn't let Linux PCs into tournaments."}, {"by": "x", "date": dt.date(2026, 12, 2), "source": "https://x.example/y"}
    good = {"status": "platform_requirements_satisfied", "profile": "proton-runtime", "steam_appid": 1, "notes": [{**note, **by, "store": "epic"}], "proton": {"use": "Proton 11.0-3", **by}}
    assert ggm.validate_notes(good, "x") == [] == ggm.validate_notes({"offline_play": "story mode", "status": "pending_publisher_authorization"}, "x")
    for bad in ({"notes": []}, {"notes": [note]}, {"notes": [{**note, **by, "say": "no sentence"}]}, {"notes": [{**note, **by, "say": "Type `sudo x` in a terminal."}]}, {"notes": [{**note, **by, "store": "ea"}]},
                {"notes": [{**note, **by, "date": "2026"}]}, {"notes": [{**note, **by, "text": "x"}]}, {"proton": {"use": "GE-Proton11-14", **by}}, {"proton": {"use": "Proton Experimental"}},
                {"proton": {**good["proton"], "avoid": "Proton 10.0-4"}}, {"steam_appid": None}, {"status": "not_tested"}, {"profile": "native-linux"}, {"offline_play": "story mode"},
                {"offline_play": "", "status": "pending_publisher_authorization"},
                {"offline_play": "story mode", "status": "pending_publisher_authorization", "steamos_only": {"seen": "x"}},
                *({"notes": [{**note, **by, **x}]} for x in (
                    {"on_crash": False}, {"on_crash": "yes"}, {"date": dt.date.today() + dt.timedelta(1)}, {"date": dt.date(2019, 12, 31)}, {"date": dt.datetime(2026, 12, 2, 1, 2)},
                    {"source": "https://x.example/a)b"}, {"by": "a\x1b[2Jb"}, {"by": ""}, {"say": "Pick GE-Proton for this game."}, {"say": "Pick Proton-CachyOS for this game."},
                    {"say": "Start it with SteamOS=1 to play."}, *({"say": f"Pick {x} for this game."} for x in (
                        "Proton GE", "GE Proton", "ProtonGE", "Proton-GE", "Proton EM", "Proton-Sarek", "Glorious Eggroll's version", "CachyOS's Proton", "Steam's SteamOS mode",
                        "proton-ge-custom", "proton-cachyos", "umu-proton", "dwproton", "Proton 9 GE", "Proton 9.0-GE", "Proton-tkg", "or set SteamDeck to 1"))))):
        assert ggm.validate_notes({**good, **bad}, "x"), bad
    for when, say in itertools.product((True, "at-start"), (note["say"], "Pick Proton Experimental for this game.", "Install Proton EasyAntiCheat Runtime first.", "Pick Proton 11.0-3 or Proton Hotfix.", "With Proton, the anti-cheat may ban you.", "It runs through Proton.")):
        assert ggm.validate_notes({**good, "notes": [{**note, **by, "say": say, "on_crash": when}]}, "x") == [], say


def test_the_list_cites_only_announcements_whose_words_are_on_record():
    """A Steam announcement that data/games/games.yaml cites since 2026-12-22 has its checked words in a steam-announcements.json."""
    record = {q["url"]: q for p in sorted((REPO / "evidence").glob("*/steam-announcements.json")) for q in json.loads(p.read_text(encoding="utf-8"))}
    assert record and all(q["quotes"] and q["url"].endswith("/" + q["gid"]) for q in record.values())
    cited = {s for g in load_games()["games"] for s in [*g["sources"], *(t["source"] for t in g.get("trust_signals") or [])]
             if "/steam_community_announcements/" in s}
    assert len(cited) > 20 and cited <= set(record), cited - set(record)
