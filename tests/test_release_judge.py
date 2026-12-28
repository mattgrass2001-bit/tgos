"""lab/release_judge.py decides whether a release test stage passed. The fixtures are trimmed copies of real lab logs: the
0.1.0 -> 0.1.1 update (good update, but its negative step wrongly shared the signed digest), the corrected negative run,
leaving TGOS 0.1.1 (which left the General block behind) and the 0.1.1 security suite (N-08a failed)."""
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from fake_release_lab import PUBLISHED, nvidia_update_log, with_states

REPO = Path(__file__).resolve().parents[1]
FIX = Path(__file__).resolve().parent / "fixtures" / "release-judge"
spec = importlib.util.spec_from_file_location("release_judge", REPO / "lab" / "release_judge.py")
rj = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rj)


UP = "ssh up in the new boot after 41s; system state: running\n--- failed units: none\n"
STARTS = ("reboot into the new deployment (default entry)", "bootc rollback (previous deployment becomes the default)", "roll forward again (bootc rollback swaps back)",
          "reboot into stock Bazzite")


def text(name: str) -> str:
    """The fixtures were trimmed when nobody judged the state of a start (D-485) or the NVIDIA edition's rule for updates: what the scripts write about them is put in here."""
    log = (FIX / name).read_text(encoding="utf-8")
    if name.startswith("nvidia"):
        return log + UP + "--- update rule: in force\n"
    return "".join(line + (UP if line.rstrip("\n").endswith(STARTS) else "") for line in log.splitlines(True))


# step 1's record of 0.1.1 (lab/release-build.sh writes one since 0.1.2), with the digests that the fixtures name
BUILT_0_1_1 = ("desktop:     localhost/tgos:0.1.1 id " + "1" * 64 + " registry sha256:881e1c32b792" + "0" * 52 + "\n"
               "nvidia-open: localhost/tgos-nvidia:0.1.1 id " + "2" * 64 + " registry sha256:2cbf5d4d55aa" + "0" * 52 + "\n")


def failed(j) -> list[str]:
    return [name for ok, name, _ in j.rows if not ok]


def test_real_update_passes_and_wrong_versions_fail():
    assert rj.judge_update(text("update-0.1.0-to-0.1.1.txt"), "0.1.0", "0.1.1", BUILT_0_1_1).ok
    assert not rj.judge_update(text("update-0.1.0-to-0.1.1.txt"), "0.1.1", "0.1.2", BUILT_0_1_1).ok


@pytest.mark.parametrize("old,new,label", [
    ("--- attestation: met_on_virtual_tpm", "--- attestation: not_met", "attestation"),
    ("authenticated: authenticated", "authenticated: UNAUTHENTICATED", "attestation"),
    ("measured mode: protected", "measured mode: general", "attestation"),
    ("seal: ok", "seal: mismatch", "attestation"),
])
def test_update_needs_an_authenticated_protected_met_attestation_after_every_boot(old, new, label):
    j = rj.judge_update(text("update-0.1.0-to-0.1.1.txt").replace(old, new), "0.1.0", "0.1.1", BUILT_0_1_1)
    assert [n for n in failed(j) if label in n] == [f"{s}: attestation" for s in ("before", "after update", "rolled back", "rolled forward")]


NEW = " | key proof: certified | failing: none"
OLD = "--- attestation: not_met | trust: untrusted | authenticated: authenticated | measured mode: protected | seal: ok | key proof: missing | failing: TPM-1"


def judged_by_0_9(name: str, old: str, new: str, changes: dict[int, tuple[str, str]] = {}) -> str:
    """The log of `name` as a verifier of 0.9 would have it: the attestations of the older version have no key proof (D-365).
    `changes`: in the attestation with that number, one text in place of another."""
    out, n, version = [], -1, None
    log = FALLBACK if name == "fallback" else text(name)
    for line in re.sub(r"\b0\.1\.([0145])\b", lambda m: old if m[1] in "04" else new, log).splitlines():
        if line.startswith("booted "):
            version = old if line.split()[2].endswith(f"-tgos.{old}") else new
        if line.startswith("--- attestation:"):
            n += 1
            line = OLD if version == old else line + NEW
            line = line.replace(*changes.get(n, ("", "")))
        out.append(line)
    return "\n".join(out)


def rule_in_force(log: str) -> str:
    return re.sub(r"^(booted .*)$", r"\1\n--- update rule: in force", log, flags=re.M)


def test_a_verifier_of_0_9_says_not_met_for_the_older_version_and_that_is_what_the_update_needs():
    """D-365: without this, the release run of 0.9 would stop at its second step, although nothing is wrong."""
    log = rule_in_force(judged_by_0_9("update-0.1.0-to-0.1.1.txt", "0.1.10", "0.9.0"))
    assert log.count(OLD) == 2 and failed(rj.judge_update(log, "0.1.10", "0.9.0", BUILT_0_1_1.replace("0.1.1", "0.9.0"))) == []
    assert failed(rj.judge_fallback(judged_by_0_9("fallback", "0.1.10", "0.9.0"), "0.1.10", "0.9.0")) == []


@pytest.mark.parametrize("n,change,label", [
    (0, ("failing: TPM-1", "failing: SB-1,TPM-1"), "before"),                             # something else is wrong with the older version too
    (0, ("seal: ok", "seal: mismatch"), "before"),
    (0, (OLD, "--- attestation: met_on_virtual_tpm | trust: virtual | authenticated: authenticated | measured mode: protected | seal: ok | key proof: missing | failing: none"), "before"),  # the verifier does not insist
    (1, ("key proof: certified", "key proof: missing"), "after update"),                  # the new version proves nothing, and nobody minds
    (1, (NEW, ""), "after update"),                                                       # the verifier is an old one
    (3, ("failing: none", "failing: K-10"), "rolled forward"),
])
def test_what_a_verifier_of_0_9_says_must_be_exactly_that(n, change, label):
    log = rule_in_force(judged_by_0_9("update-0.1.0-to-0.1.1.txt", "0.1.10", "0.9.0", {n: change}))
    assert failed(rj.judge_update(log, "0.1.10", "0.9.0", BUILT_0_1_1.replace("0.1.1", "0.9.0"))) == [f"{label}: attestation"]


def test_the_lab_prints_the_lines_that_the_judge_reads():
    """The line comes from the two scripts' own Python, run on the verifier's answers."""
    met = {"verdicts": {"eac_linux_v2_platform_requirements": {"state": "met_on_virtual_tpm", "failing": []}, "hardware_trust": "virtual"},
           "boot": {"mode": "protected", "boot_seal": {"state": "ok"}}, "checks": [], "attestation_key": {"proof": "certified"}}
    old = {**met, "verdicts": {"eac_linux_v2_platform_requirements": {"state": "not_met", "failing": ["TPM-1"]}, "hardware_trust": "untrusted"}, "attestation_key": {"proof": "missing"}}
    before = {k: v for k, v in met.items() if k != "attestation_key"}
    for script in ("image-update-test.sh", "image-nvidia-test.sh"):
        before_it, after_it = (REPO / "lab" / script).read_text(encoding="utf-8").split("--- attestation:", 1)
        code = before_it.rsplit("<<'EOF'\n", 1)[1] + "--- attestation:" + after_it.split("\nEOF\n", 1)[0]
        for result, proof, failing in ((met, "certified", "none"), (old, "missing", "TPM-1"), (before, "none", "none")):
            done = subprocess.run([sys.executable, "-I", "-c", code.replace("open(sys.argv[1]).read()", "sys.stdin.read()"), "unused"],
                                  input=json.dumps({"result": result, "agent_check": "authenticated"}), capture_output=True, text=True, check=True)
            assert rj.ATTEST.search(done.stdout).groups()[5:] == (proof, failing), (script, done.stdout)


def test_update_log_that_stops_early_fails():
    t = text("update-0.1.0-to-0.1.1.txt")
    j = rj.judge_update(t[:t.index("bootc rollback")], "0.1.0", "0.1.1", BUILT_0_1_1)
    assert "rolled back: booted tgos 0.1.0" in failed(j) and "rolled forward: attestation" in failed(j)


def test_negative_step_that_accepted_the_images_fails():
    assert len(failed(rj.judge_negative(text("update-0.1.0-to-0.1.1.txt")))) == 6


def test_corrected_negative_run_passes():
    assert rj.judge_negative(text("negative-rerun.txt")).ok


def test_refusal_for_another_reason_is_not_a_signature_refusal():
    # A registry that is down also makes bootc fail and stage nothing.
    t = text("negative-rerun.txt")
    for pat in rj.REFUSAL.values():
        t = pat.sub("connection refused", t)
    assert failed(rj.judge_negative(t)) == ["unsigned image: refused because of its signature",
                                            "foreign image: refused because of its signature"]


FALLBACK = """
=================== [16:00:00Z] fallback: before the update to 0.1.5
booted    registry.tgos.lab:5000/tgos:0.1.4 45.20261125-tgos.0.1.4 sha256:3e48ed4fe4ee
--- attestation: met_on_virtual_tpm | trust: virtual | authenticated: authenticated | measured mode: protected | seal: ok

=================== [16:01:00Z] fallback: bootc switch --enforce-container-sigpolicy registry.tgos.lab:5000/tgos:0.1.5
rc=0

=================== [16:02:00Z] fallback: one restart by hand, the rest is up to the system
after 200s; system state: running
--- health check results of every start
2026-12-08T16:03:00Z 45.20261125-tgos.0.1.5 fail 11111111-aaaa
2026-12-08T16:04:00Z 45.20261125-tgos.0.1.5 fail 22222222-bbbb
2026-12-08T16:05:00Z 45.20261125-tgos.0.1.4 pass 33333333-cccc

=================== [16:06:00Z] fallback: the system that came back
booted    registry.tgos.lab:5000/tgos:0.1.4 45.20261125-tgos.0.1.4 sha256:3e48ed4fe4ee
--- attestation: met_on_virtual_tpm | trust: virtual | authenticated: authenticated | measured mode: protected | seal: ok
"""


def test_fallback():
    assert rj.judge_fallback(FALLBACK, "0.1.4", "0.1.5").ok
    last = "2026-12-08T16:05:00Z 45.20261125-tgos.0.1.4 pass 33333333-cccc\n"
    stuck = FALLBACK.replace(last, "")                                                  # only the new version ever started
    assert failed(rj.judge_fallback(stuck, "0.1.4", "0.1.5")) == ["0.1.4 came back without a person"]
    never = re.sub(r".*tgos\.0\.1\.5 fail.*\n", "", FALLBACK)                           # the new version never started: nothing was tested
    assert failed(rj.judge_fallback(never, "0.1.4", "0.1.5")) == ["0.1.5 started and failed its health check"]
    head, tail = FALLBACK.split("the system that came back", 1)
    weak = head + "the system that came back" + tail.replace("measured mode: protected", "measured mode: general")
    assert failed(rj.judge_fallback(weak, "0.1.4", "0.1.5")) == ["after: attestation"]
    assert not rj.judge_fallback("", "0.1.4", "0.1.5").ok


# The way back (`bootc rollback` on stock Bazzite) is part of the test since 0.1.5; the recorded 0.1.1 log ends before it.
BACK = """
=================== [15:01:00Z] bootc rollback on stock Bazzite
Next boot: rollback deployment
rc=0
ssh back after 40s; system state: running

=================== [15:02:00Z] back: tgos-dev
--- os-release: NAME="TGOS" VERSION="45.20261125-tgos.0.1.5 (Bazzite 45.20261125, Kinoite)"
--- /proc/cmdline: BOOT_IMAGE=(hd0,gpt3)/boot/ostree/x/vmlinuz root=UUID=1 rw lockdown=integrity tgos.mode=protected
--- /boot/grub2/custom.cfg
1:### BEGIN TGOS GENERAL MODE ENTRIES (managed by 'tgos bootentries regenerate' - do not edit this block) ###
23:\tlinux ($root)/boot/ostree/default-82785ba11143516613007518fc57b558e30bcba6f4f87b2d1b84fb8499263ae5/vmlinuz-7.3.5-ogc3.1.fc45.x86_64 root=UUID=cdb68a76-bcce-4cbd-bbd3-96ad0b9b2e2f rootflags=subvol=/root rw boot=UUID=5c90dc18-1fae-4ba9-aa3b-7e4a59d02895 console=tty0 console=ttyS0 ostree=/ostree/boot.1/default/82785ba11143516613007518fc57b558e30bcba6f4f87b2d1b84fb8499263ae5/0 bluetooth.disable_ertm=1 tgos.mode=general
--- verdict: EAC Linux v2 platform requirements: MET_ON_VIRTUAL_TPM
"""
BACK_FACTS = [f"back: {x}" for x in ("rollback accepted", "TGOS booted", "Protected Gaming Mode", "General-mode entries written again", "verdict")]


def test_leave_finds_the_general_block_tgos_0_1_1_left_behind():
    assert failed(rj.judge_leave(text("leave-0.1.1.txt") + BACK)) == ["General-mode block removed from custom.cfg"]


def test_the_script_does_not_cut_off_what_the_judge_looks_for():
    """Review LAB-1: the marker is the last word of a long line, and inspect() cut every line of custom.cfg at 230 characters."""
    script = (REPO / "lab" / "image-leave-test.sh").read_text(encoding="utf-8")
    cut = int(re.search(r"/boot/grub2/custom\.cfg \| cut -c1-(\d+)", script)[1])
    longest = max(len(line) for line in BACK.splitlines())
    assert longest > 400 and cut > 2 * longest, (cut, longest)


def test_leave_needs_the_way_back():
    assert failed(rj.judge_leave(text("leave-0.1.1.txt")))[1:] == [*BACK_FACTS[:2], "back: no service failed", *BACK_FACTS[2:]]
    for old, new, fact in (('NAME="TGOS"', 'NAME="Bazzite"', BACK_FACTS[1]), ("rw lockdown=integrity tgos.mode=protected", "rw", BACK_FACTS[2]),
                           ("BEGIN TGOS", "", BACK_FACTS[3]), ("MET_ON_VIRTUAL_TPM", "NOT_MET  failing: PM-2", BACK_FACTS[4]), ("rc=0", "rc=1", BACK_FACTS[0])):
        assert old in BACK and failed(rj.judge_leave(text("leave-0.1.1.txt") + BACK.replace(old, new)))[1:] == [fact], fact


def test_leave_passes_without_the_block_and_fails_with_a_leftover_parameter():
    head, after = text("leave-0.1.1.txt").split("after: ", 1)
    clean = head + "after: " + "\n".join(l for l in after.splitlines() if "TGOS GENERAL MODE" not in l) + "\n" + BACK
    assert rj.judge_leave(clean).ok
    leftover = head + "after: " + clean.split("after: ", 1)[1].replace("--- /proc/cmdline: ", "--- /proc/cmdline: lockdown=integrity ", 1)
    assert failed(rj.judge_leave(leftover)) == ["no TGOS protected parameter on the command line"]


def suite_of(name: str) -> dict:
    return with_states(json.loads((REPO / name).read_text(encoding="utf-8")))


def test_a_failed_unit_in_a_phase_of_the_suite_fails_the_suite():
    name = "evidence/M6/tgos-dev-0.1.10/security-report.json"
    j = rj.judge_suite(suite_of(name))
    assert j.ok and "10 phases" in j.report()
    assert failed(rj.judge_suite(json.loads((REPO / name).read_text()))) == ["no service failed in the start of a phase"]                 # nobody asked
    for phase, state, units, ok in (("general", "degraded", "some.service", False), ("protected", "degraded", "", False), ("protected", "starting", "", False),
                                    ("protected", "running", "a.mount", False), ("protected", "running", "NOT READ", False), ("sb-off", "running", "", True),
                                    ("sb-off", "degraded", "systemd-modules-load.service some.service", False), ("protected", "degraded", "systemd-modules-load.service", False)):
        doc = suite_of(name)
        for t in doc["tests"]:
            if t["phase"] == phase:
                t["precondition_observed"] |= {"system_state": state, "failed_units": units}
        assert failed(rj.judge_suite(doc)) == ([] if ok else ["no service failed in the start of a phase"]), (phase, state, units)


def test_the_suite_asks_what_the_judge_reads(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(REPO / "tests" / "system"))
    from types import SimpleNamespace
    from securitysuite import cases
    (tmp_path / "systemctl").write_text("#!/bin/sh\n[ $1 != is-system-running ] || { echo degraded; exit 1; }\nprintf '%s' \"$UNITS\"; exit $RC\n")
    (tmp_path / "systemctl").chmod(0o755)
    for units, rc, seen in (("a.service loaded failed failed A\nrun-b\\x2dc.mount loaded failed failed B\n", "0", "a.service run-b\\x2dc.mount"), ("", "0", ""), ("", "1", "NOT READ")):
        env = {**os.environ, "PATH": f"{tmp_path}:{os.environ['PATH']}", "UNITS": units, "RC": rc}
        r = subprocess.run(["bash", "-c", cases.PRECONDITION_PROBE], capture_output=True, text=True, env=env)
        obs, _ = cases.precondition_probe(SimpleNamespace(lab=SimpleNamespace(sudo=lambda script, timeout: (r.returncode, r.stdout, r.stderr))))
        assert (obs["system_state"], obs["failed_units"]) == ("degraded", seen)
    source = (REPO / "tests/system/securitysuite/cases.py").read_text(encoding="utf-8")
    assert '"virt", "system_state", "failed_units",\n' in source[source.index("r.precondition_observed = {"):]


def test_suite_needs_every_test_and_no_failure():
    doc = suite_of("tests/fixtures/release-judge/suite-0.1.1.json")
    assert failed(rj.judge_suite(doc)) == ["no failed or errored test"]           # N-08a
    for t in doc["tests"]:
        t["outcome"] = "PASS" if t["id"] == "N-08a" else t["outcome"]
    assert rj.judge_suite(doc).ok
    assert "complete suite" in failed(rj.judge_suite({"tests": doc["tests"][:10]}))
    without = [t for t in doc["tests"] if t["id"] != "N-06"]
    for other in (doc["tests"][0], {**doc["tests"][0], "id": "N-99"}):                                     # 35 records, and one case is not among them
        j = rj.judge_suite({"tests": without + [other]})
        assert failed(j) == ["complete suite"] and "missing: N-06; twice or unknown: " + other["id"] in j.report()
    assert failed(rj.judge_suite({"tests": doc["tests"] + doc["tests"][:1]})) == ["complete suite"]             # all 35, and one of them twice
    n08a = next(t for t in doc["tests"] if t["id"] == "N-08a")
    n08a["notes"] = ["NOT EXECUTED on this target (no test module could be built): module-unsigned (module file not available)"]
    assert failed(rj.judge_suite(doc)) == ["no passed test left a part of its attack out"]
    n08a["notes"] = ["ptrace-own-child: allowed"]
    doc["tests"][0]["outcome"] = "NOT_EXECUTABLE"                                 # P-01 silently skipped
    assert failed(rj.judge_suite(doc)) == ["only the tests no lab VM can run (X-*) not executable"]
    assert not rj.judge_suite({}).ok


def test_the_judge_knows_the_suite_s_cases_by_name(monkeypatch):
    monkeypatch.syspath_prepend(str(REPO / "tests" / "system"))
    from types import SimpleNamespace

    from securitysuite import cases
    ids = [t.meta["id"] for ph in cases.PHASES for t in ph.tests] + [r.id for r in cases.not_executable_results(SimpleNamespace(phase=None))]
    assert sorted(ids) == sorted(rj.SUITE_IDS)


def test_nvidia_image_boot_without_a_gpu():
    assert rj.judge_nvidia(text("nvidia-0.1.1.txt"), "0.1.1", BUILT_0_1_1).ok
    assert failed(rj.judge_nvidia(text("nvidia-0.1.1.txt"), "0.1.2", BUILT_0_1_1.replace("0.1.1", "0.1.2"))) == ["NVIDIA image 0.1.2 booted", "NVIDIA image: the tgos-nvidia image of this build"]


def test_nvidia_signature_refusal_or_foreign_signer_fails():
    t = text("nvidia-0.1.1.txt")
    sig = "kernel accepted the driver's signature in Protected Gaming Mode"
    assert failed(rj.judge_nvidia(t.replace("No such device", "Key was rejected by service"), "0.1.1", BUILT_0_1_1)) == [sig]
    assert failed(rj.judge_nvidia(t.replace("No such device", "").replace("No NVIDIA GPU found", ""), "0.1.1", BUILT_0_1_1)) == [sig]
    # the kernel refused in words that are not on the judge's list, and another program did not find the card
    other = t.replace("'nvidia': No such device", "'nvidia': Operation not permitted").replace("NVRM: No NVIDIA GPU found", "") + "some.service: /dev/nvidiactl: No such device or address\n"
    assert failed(rj.judge_nvidia(other, "0.1.1", BUILT_0_1_1)) == [sig]
    assert failed(rj.judge_nvidia(t.replace("signer: ublue kernel", "signer: local MOK", 1), "0.1.1", BUILT_0_1_1)) == ["all five NVIDIA modules signed by Universal Blue"]


def test_the_image_that_started_is_the_one_that_was_built():
    """A version number does not name an image: 0.1.9 and 0.1.10 had four builds each. The other edition and another build have the right number, and are not what is released."""
    update, nvidia = text("update-0.1.0-to-0.1.1.txt"), text("nvidia-0.1.1.txt")
    both = [f"{s}: the tgos image of this build" for s in ("after update", "rolled forward")]
    assert failed(rj.judge_update(update.replace("/tgos:0.1.1", "/tgos-nvidia:0.1.1"), "0.1.0", "0.1.1", BUILT_0_1_1)) == both
    assert failed(rj.judge_update(update.replace("881e1c32b792", "b" * 12), "0.1.0", "0.1.1", BUILT_0_1_1)) == both
    at = update.index("roll forward again")
    assert failed(rj.judge_update(update[:at] + update[at:].replace("881e1c32b792", "b" * 12), "0.1.0", "0.1.1", BUILT_0_1_1)) == both[1:]
    assert failed(rj.judge_nvidia(nvidia.replace("2cbf5d4d55aa", "b" * 12), "0.1.1", BUILT_0_1_1)) == ["NVIDIA image: the tgos-nvidia image of this build"]
    for record in ("", BUILT_0_1_1.replace("0.1.1", "0.1.2")):
        assert failed(rj.judge_update(update, "0.1.0", "0.1.1", record)) == both


# D-230: bootupd's records may differ from the base's when they name the shim and GRUB that the image carries
RIGHT = "bootupd-record: bootupd's records are right: {'grub2': '1:2.12-84.fc45', 'shim': '16.1-7'}\n"
REFCHECK = (f"# boot-path reference check\nOK      {'c' * 64}  efi/grub2/1:2.12-84.fc45/EFI/fedora/grubx64.efi  (grub-allowlist.json)\n"
            f"OK      {'d' * 64}  efi/shim/16.1-7/EFI/fedora/shimx64.efi  (shim-allowlist.json)\nmissing: 0\n")
ALL_READ = "root-programs: 36 programs run with more rights than the person who starts them (14 with file capabilities), and all of them were read\n"
WINDOWS, NOT_TRIED = rj.WINDOWS_WORK + "\n", "windows: not tried, because this machine has no /dev/udmabuf, and KWin cannot draw without a graphics card then\n"
NAMED, PROGRAMS = "bootupd's records name the image's shim and GRUB (D-230)", "every program with root's rights was read (D-231)"


# K-10: the end of the build log, where the image's own list is made and counted
OWN_ENTRY = "boot files: the image's own list gets 7.3.9-ogc1.1.fc45.x86_64 initramfs b5e382bdf19d as image build 45.20261221-tgos.0.1.10\n"
LIST_STEP = "+ BASE_IMAGE=ghcr.io/ublue-os/bazzite@sha256:f465\n+ TGOS_IMAGE_VERSION=45.20261221-tgos.0.1.10\n+ python3 -I -B -\n"
LIST_COUNTED = "+ python3 -I -B -\n9 entries in /usr/lib/tgos/data/reference/boot-files.json; 0 problems\n+ rm -rf '/var/tmp/*'\n"
BUILD_LOG = "## build log\n" + LIST_STEP + LIST_COUNTED
LISTED = "the list of published boot files names the image's kernel and initramfs (K-10)"


def _finished_image(tmp_path, records: str | None = RIGHT, programs: str | None = ALL_READ, refcheck: str = REFCHECK, windows: str | None = WINDOWS):
    (tmp_path / "bootc-lint.txt").write_text("lint exit code: 0\n")
    (tmp_path / "image-build.txt").write_text(BUILD_LOG)
    (tmp_path / "boot-path-refcheck.txt").write_text(refcheck)
    for name, text in (("bootupd-record.txt", records), ("root-programs.txt", programs), ("windows.txt", windows)):
        if text is not None:
            (tmp_path / name).write_text(text)


DIFF = "# podman image diff\nA /usr/bin/tgos\nA /usr/lib/tgos\n"


@pytest.mark.parametrize("diff", [None, "", "# podman image diff\n", "# podman image diff\nError: layer not known\n", DIFF.replace("A /usr/lib/tgos\n", "A /usr/lib/tgos-x\n")])
def test_a_difference_that_podman_could_not_read_is_not_an_unchanged_boot_path(tmp_path, diff):
    _finished_image(tmp_path)
    if diff is not None:
        (tmp_path / "image-diff-vs-bazzite.txt").write_text(diff)
    assert failed(rj.judge_build(tmp_path, repro=False)) == ["kernel, shim, GRUB and modules unchanged from Bazzite"]


@pytest.mark.parametrize("version", ["0.1.7", "0.1.8"])
@pytest.mark.parametrize("edition", ["desktop", "nvidia-open"])
def test_the_differences_of_real_builds_are_whole(tmp_path, version, edition):
    _finished_image(tmp_path)
    shutil.copy(Path(__file__).resolve().parents[1] / f"evidence/M4/{version}/{edition}/image-diff-vs-bazzite.txt", tmp_path)
    assert failed(rj.judge_build(tmp_path, repro=False)) == []


@pytest.mark.parametrize("edition", ["desktop", "nvidia-open"])
def test_the_real_build_of_0_1_9_had_its_boot_files_in_the_list(edition):
    assert rj.listed_boot_files((Path(__file__).resolve().parents[1] / f"evidence/M4/0.1.9/{edition}/image-build.txt").read_text())


@pytest.mark.parametrize("log", [
    BUILD_LOG.replace("+ python3 -I -B -\n", "+ python3 -I -B -\n" + OWN_ENTRY, 1),     # the first release run of 0.1.10's candidate (E-505)
    BUILD_LOG.replace("0 problems", "1 problems"), "## build log\n" + LIST_STEP, "## build log\n" + LIST_COUNTED, ""])
def test_a_build_that_had_to_list_its_own_boot_files_is_no_release(tmp_path, log):
    """Only the image itself would know them: a verifier with the repository's list says not_met (K-10)."""
    _finished_image(tmp_path)
    (tmp_path / "image-diff-vs-bazzite.txt").write_text(DIFF)
    (tmp_path / "image-build.txt").write_text(log)
    assert failed(rj.judge_build(tmp_path, repro=False, release=True)) == [LISTED]
    assert failed(rj.judge_build(tmp_path, repro=False)) == []           # a developer build: its initramfs may be newer than the last release's
    (tmp_path / "image-build.txt").write_text(BUILD_LOG)
    assert failed(rj.judge_build(tmp_path, repro=False, release=True)) == []


@pytest.mark.parametrize("windows, good", [
    (WINDOWS, True), (NOT_TRIED, False), (None, False), ("", False), (WINDOWS + "Traceback (most recent call last):\n", False),
    ("The windows of the look do not work in this image:\n  KWin has ended after this: the first window\n", False)])
def test_nobody_gets_an_image_in_which_no_window_was_opened(tmp_path, windows, good):
    _finished_image(tmp_path, windows=windows)
    (tmp_path / "image-diff-vs-bazzite.txt").write_text(DIFF)
    for release in False, True:
        assert failed(rj.judge_build(tmp_path, repro=False, release=release)) == ([] if good else ["windows were opened in the image itself (D-505)"])
    text = (REPO / "packaging/look/try-windows.py").read_text()
    assert f'"{rj.WINDOWS_WORK}"' in text and f'"{NOT_TRIED.strip()}"' in text


def test_the_release_build_asks_for_the_list():
    lines = [ln for ln in (REPO / "lab/release-build.sh").read_text().splitlines() if 'release_judge.py" build' in ln]
    assert len(lines) == 2 and all(" --release " in ln for ln in lines)


def test_build_evidence(tmp_path):
    _finished_image(tmp_path)
    (tmp_path / "image-diff-vs-bazzite.txt").write_text(DIFF)
    (tmp_path / "reproducibility.txt").write_text("RESULT: identical image id (config + layer digests)\n")
    assert rj.judge_build(tmp_path, repro=True).ok
    (tmp_path / "image-diff-vs-bazzite.txt").write_text(DIFF + "C /usr/lib/modules/7.3.5/vmlinuz\n")
    (tmp_path / "reproducibility.txt").write_text("RESULT: image ids DIFFER; differing layer content follows\n")
    assert failed(rj.judge_build(tmp_path, repro=True)) == ["kernel, shim, GRUB and modules unchanged from Bazzite", "bit-identical rebuild"]
    # the judge names no kernel version: 0.1.8's kernel 7.3.6 is judged the same way (kernel part's needs)
    (tmp_path / "image-diff-vs-bazzite.txt").write_text(DIFF + "C /usr/lib/modules/7.3.6-ogc4.1.fc45.x86_64/vmlinuz\n")
    assert failed(rj.judge_build(tmp_path, repro=True)) == ["kernel, shim, GRUB and modules unchanged from Bazzite", "bit-identical rebuild"]


# D-115: TGOS's own initramfs may differ from the base's, and nothing else below the boot payload paths
K = "7.3.6-ogc4.1.fc45.x86_64"
D1, D2 = "a" * 64, "b" * 64


def _initramfs_build(tmp_path, diff: str, evidence: str | None, records: str | None = RIGHT, programs: str | None = ALL_READ, refcheck: str = REFCHECK):
    _finished_image(tmp_path, records, programs, refcheck)
    (tmp_path / "image-diff-vs-bazzite.txt").write_text(DIFF + diff)
    if evidence is not None:
        (tmp_path / "initramfs.txt").write_text(evidence)
    return failed(rj.judge_build(tmp_path, repro=False))


OWN = f"C /usr/lib/modules/{K}\nC /usr/lib/modules/{K}/initramfs.img\n"
RECORDED = f"image: {D1}  /usr/lib/modules/{K}/initramfs.img\nrecord: {D1}  /usr/lib/modules/{K}/initramfs.img\n"
UNCHANGED = "kernel, shim, GRUB and modules unchanged from Bazzite"


def test_build_accepts_tgos_initramfs_as_recorded(tmp_path):
    assert _initramfs_build(tmp_path, OWN, RECORDED) == []


@pytest.mark.parametrize("diff, evidence", [
    (OWN, None),                                                                    # no evidence of the initramfs
    (OWN, RECORDED.replace(f"record: {D1}", f"record: {D2}")),                      # the image's file is not the recorded one
    (OWN, f"image: {D1}  /usr/lib/modules/{K}/initramfs.img\nrecord: none\n"),     # no build record
    (OWN + f"C /usr/lib/modules/{K}/vmlinuz\n", RECORDED),                          # the kernel changed too
    (OWN + f"A /usr/lib/modules/{K}/extra/rogue.ko\n", RECORDED),                   # a module added
    (f"A /usr/lib/modules/{K}/initramfs.img\n", RECORDED),                          # added, not changed
    (OWN + "C /usr/lib/efi/shim/16.1-7/EFI/fedora/shimx64.efi\n", RECORDED),        # shim changed
    (OWN.replace(K, "7.3.7"), RECORDED),                                            # another kernel's initramfs
    (OWN, RECORDED + RECORDED.replace(K, "7.3.7")),                                 # two kernels
    # review RP-5: exactly one line for the image's file and one for the record, both well formed
    (OWN, RECORDED.replace(f"image: {D1}", f"image: {D2}") + RECORDED.split("\n")[0] + "\n"),  # a later image line agrees
    (OWN, RECORDED + RECORDED),                                                     # every line twice
    (OWN, RECORDED.replace(f"record: {D1}", f"record: {D2}") + f"record: {D1}  /usr/lib/modules/{K}/initramfs.img\n"),
    (OWN, RECORDED.replace(f"/{K}/", f"/{K} x/")),                                  # a name with a blank: unread lines
    (OWN, RECORDED + f"image: {D2}  /usr/lib/modules/{K} x/initramfs.img\n"),      # a second kernel the pattern cannot read
    (OWN, RECORDED.split("\n")[1] + "\n"),                                          # the record alone
])
def test_build_refuses_anything_but_the_recorded_initramfs(tmp_path, diff, evidence):
    assert _initramfs_build(tmp_path, diff, evidence) == [UNCHANGED]


RECORDS = "C /usr/lib/bootupd\nC /usr/lib/bootupd/updates\nC /usr/lib/bootupd/updates/BIOS.json\nC /usr/lib/bootupd/updates/EFI.json\n"
WRONG = ("bootupd-record: EFI.json says {'grub2': '1:2.12-83.fc45', 'shim': '16.1-7'}, the image carries {'grub2': '1:2.12-84.fc45', 'shim': '16.1-7'} (KI-275, D-230)\n")


def test_build_accepts_bootupds_records_that_name_the_images_files(tmp_path):
    assert _initramfs_build(tmp_path, OWN + RECORDS, RECORDED) == []
    rows = {name: detail for ok, name, detail in rj.judge_build(tmp_path, repro=False).rows}
    assert "bootupd's records name the image's shim and GRUB (D-230)" in rows[UNCHANGED] and rows[NAMED] == "grub2 1:2.12-84.fc45, shim 16.1-7"


@pytest.mark.parametrize("records, refcheck", [
    (None, REFCHECK), ("", REFCHECK), (WRONG, REFCHECK), (RIGHT + RIGHT, REFCHECK), (RIGHT + WRONG, REFCHECK),
    ("Traceback (most recent call last):\nModuleNotFoundError: No module named 'x'\n", REFCHECK),
    (RIGHT.replace("}", "} and more"), REFCHECK), (RIGHT.replace("'shim'", "'other'"), REFCHECK), (RIGHT.replace(", 'shim': '16.1-7'", ""), REFCHECK),
    (RIGHT.replace("2.12-84", "2.12-1"), REFCHECK),                                               # another version than the one that was judged
    (RIGHT.replace("16.1-7", "16.1-70"), REFCHECK), (RIGHT, REFCHECK.replace("16.1-7", "16.1-8")),
    (RIGHT, "missing: 0\n"), (RIGHT, REFCHECK.replace(REFCHECK.splitlines(True)[2], "")),
    (RIGHT, REFCHECK + f"OK      {'e' * 64}  efi/grub2/1:2.12-85.fc45/EFI/fedora/grubx64.efi  (grub-allowlist.json)\n")])
def test_wrong_records_fail_also_when_the_build_left_them_alone(tmp_path, records, refcheck):
    """KI-275 itself: the base's records are wrong, the build does not touch them, and the image's difference from the base shows nothing."""
    assert _initramfs_build(tmp_path, OWN, RECORDED, records=records, refcheck=refcheck) == [NAMED]


@pytest.mark.parametrize("programs", [
    None, "", ALL_READ + ALL_READ, ALL_READ.replace("read", "read, but"), "root-programs: /usr/bin/x has 4755 root:root, setuid: read it, then change image/build/root-programs.py (D-231)\n",
    ALL_READ + "root-programs: cannot tell: [Errno 5] Input/output error\n", "Traceback (most recent call last):\n"])
def test_a_finished_image_with_a_program_that_nobody_read_fails(tmp_path, programs):
    assert _initramfs_build(tmp_path, OWN, RECORDED, programs=programs) == [PROGRAMS]


def test_podmans_own_lines_do_no_harm(tmp_path):
    noise = "time=\"2026-12-22T18:00:00Z\" level=warning msg=\"a word of podman's own\"\n"
    assert _initramfs_build(tmp_path, OWN + RECORDS, RECORDED, records=noise + RIGHT, programs=noise + ALL_READ) == []


@pytest.mark.parametrize("line", ["D /boot", "A /boot", "C /boot", "D /usr/lib/efi", "C /usr/lib/efi", "D /usr/lib/bootupd", "A /usr/lib/ostree-boot", "C /usr/lib/ostree-boot", "D /usr/lib/modules"])
def test_a_folder_of_the_boot_path_that_changed_as_a_whole_fails(tmp_path, line):
    assert _initramfs_build(tmp_path, "C /usr/lib/modules\n" + OWN + RECORDS + line + "\n", RECORDED) == [UNCHANGED]
    assert _initramfs_build(tmp_path, "C /usr/lib/modules\n" + OWN + RECORDS + "C /usr/lib/modules-load.d\nA /usr/lib/efivar.conf\nA /bootx\n", RECORDED) == []


def test_the_builds_warning_names_the_same_folders():
    text = (Path(__file__).resolve().parents[1] / "lab/image-build.sh").read_text()
    pattern = re.compile(re.search(r"^bad=\$\(grep -E '([^']+)' ", text, re.M)[1])
    lines = [f"{k} /{p}{rest}" for k in "ACD" for p in ("boot", "usr/lib/modules", "usr/lib/efi", "usr/lib/bootupd", "usr/lib/ostree-boot", "usr/lib/modules-load.d", "usr") for rest in ("", "/x")]
    assert [x for x in lines if pattern.search(x)] == [x for x in lines if rj._PAYLOAD.search(x)]


@pytest.mark.parametrize("evidence", [None, "", WRONG, RIGHT + RIGHT, RIGHT + "bootupd-record: something else\n"])
def test_build_refuses_records_that_nothing_vouches_for(tmp_path, evidence):
    assert _initramfs_build(tmp_path, OWN + RECORDS, RECORDED, records=evidence) == [UNCHANGED, NAMED]


@pytest.mark.parametrize("diff", [
    RECORDS + "C /usr/lib/bootupd/grub2-static/configs.d/41_custom.cfg\n",                      # GRUB's configuration is no record
    RECORDS + "A /usr/lib/bootupd/updates/EFI/fedora/grubx64.efi\n",                            # a boot loader in the old place
    RECORDS + "C /usr/lib/efi/grub2/1:2.12-84.fc45/EFI/fedora/grubx64.efi\n",
    RECORDS.replace("C ", "D "), RECORDS.replace("C /usr/lib/bootupd/updates/EFI", "A /usr/lib/bootupd/updates/EFI"),
])
def test_build_refuses_other_changes_beside_bootupds_records(tmp_path, diff):
    assert _initramfs_build(tmp_path, OWN + diff, RECORDED) == [UNCHANGED]


def test_missing_evidence_never_passes(tmp_path, capsys):
    assert rj.main(["leave", str(tmp_path / "nope.txt")]) == 1
    assert "RESULT: FAIL" in capsys.readouterr().out
    assert not rj.judge_build(tmp_path, repro=False).ok
    for judge in (rj.judge_negative, rj.judge_leave, lambda t: rj.judge_update(t, "0.1.1", "0.1.2", BUILT_0_1_1)):
        assert not judge("").ok


@pytest.mark.parametrize("line, version, ok", [("in force", "0.1.6", True), ("MISSING", "0.1.6", False), (None, "0.1.6", False), (None, "0.1.5", True), ("none in this version", "0.1.5", True)])
def test_from_0_1_6_the_update_needs_the_signature_rule(line, version, ok):
    """tgos-update-rule.service: the lab changes policy.json of its VM before every update, so the rule of the new version arrives only through the service."""
    j = rj.Judge()
    j.check("an earlier fact", True)
    rj._rule(j, "after update", f"--- bootc status\n--- update rule: {line}\n" if line else "--- bootc status\n", version)
    assert j.ok is ok


# --- restarts (E-285, KI-228) -----------------------------------------------------------------------------------------------------------
def restarts_log(up=312, loops=(), n=40, order=("NRestarts", "ActiveState", "SubState", "Id"), slow=()):
    """What the runtime stage records: `uptime:`, then `systemctl show '*.service' -p Id -p NRestarts -p ActiveState -p SubState`
    (systemd prints the Service interface's NRestarts before the Unit interface's Id). slow: (service, restarts, ActiveState, SubState)."""
    blocks = []
    rows = [(f"unit{i:02d}.service", 1 if i == 3 else 0, "active", "running") for i in range(n)]
    rows += [(name, count, "activating", "auto-restart") for name, count in loops] + list(slow)
    for name, count, active, sub in rows:
        props = {"Id": name, "NRestarts": str(count), "ActiveState": active, "SubState": sub}
        blocks.append("\n".join(f"{k}={props[k]}" for k in order))
    return (f"uptime: {up}\n" if up is not None else "") + UP.split("; ")[1] + "\n\n".join(blocks) + "\nend of the services: exit 0\n"


@pytest.mark.parametrize("order", [("NRestarts", "ActiveState", "SubState", "Id"), ("Id", "NRestarts", "ActiveState", "SubState")])
def test_restarts_pass_when_no_service_loops(order):
    j = rj.judge_restarts(restarts_log(order=order))
    assert j.ok, j.report()
    assert rj.judge_restarts(restarts_log(slow=[("twice.service", 2, "active", "running")], order=order)).ok
    assert rj.judge_restarts(restarts_log(slow=[("waits.service", 0, "activating", "start")], order=order)).ok     # slow, never restarted


def test_restarts_name_the_service_that_systemd_starts_again_and_again():
    """KI-228 as the VM showed it on dev: cardwired.service, 9 restarts in 9 minutes, never in `systemctl --failed`."""
    j = rj.judge_restarts(restarts_log(loops=[("cardwired.service", 9), ("other.service", 3)]))
    assert failed(j) == ["no service was started again more than 2 times",
                         "no service that was started again is still waiting for its next try or starting"]
    assert "cardwired.service (9 times), other.service (3 times)" in j.report()


@pytest.mark.parametrize("state", [("activating", "auto-restart"), ("activating", "start"), ("failed", "auto-restart")])
def test_restarts_find_a_slow_loop_by_its_state(state):
    """A start that hangs until its limit (45 or 90 s), then 30 s of waiting: 2 restarts after five minutes (the edge-case thread's review)."""
    j = rj.judge_restarts(restarts_log(slow=[("slow.service", 2, *state)]))
    assert failed(j)[state[0] == "failed":] == ["no service that was started again is still waiting for its next try or starting"]
    assert "slow.service (2 times, " in j.report()


@pytest.mark.parametrize("log, why", [
    (restarts_log(up=120), "read at least 300 s into the start"),
    (restarts_log(up=None), "read at least 300 s into the start"),
    (restarts_log(n=5), "the restarts of the services were read"),
    ("ssh: connect to host 127.0.0.1 port 2222: Connection refused\n", "the restarts of the services were read"),
    ("", "the restarts of the services were read"),
    # 25 of 40 services arrived. What stands behind the break is not known
    (restarts_log().split("Id=unit25")[0] + "client_loop: send disconnect: Broken pipe\n", "the read is whole"),
    (restarts_log().replace("services: exit 0", "services: exit 1"), "the read is whole"),
])
def test_restarts_fail_when_the_read_is_early_or_missing(log, why):
    j = rj.judge_restarts(log)
    assert why in failed(j) and not j.ok


def test_restarts_on_the_command_line(tmp_path, capsys):
    log = tmp_path / "restarts.txt"
    log.write_text(restarts_log(loops=[("cardwired.service", 9)]))
    assert rj.main(["restarts", str(log)]) == 1
    assert "FAIL  no service was started again more than 2 times: cardwired.service (9 times)" in capsys.readouterr().out
    log.write_text(restarts_log())
    assert rj.main(["restarts", str(log)]) == 0


def test_release_test_reads_the_restarts_in_the_runtime_stage_before_its_checks(tmp_path):
    sh = (REPO / "lab" / "release-test.sh").read_text(encoding="utf-8")
    stage = sh[sh.index("if want runtime; then"):sh.index("if want suite; then")]
    assert stage.index('boot_from "$SNAP"') < stage.index('restarts "$OUT/restarts.txt"') < stage.index("image-runtime-checks.sh")
    assert 'result "no service started again and again" "$OUT/judged-restarts.txt"' in stage
    # the function itself, with a PC that has just started
    function = re.search(r"^restarts\(\) \{.*?^\}$", sh, re.M | re.S)[0]
    services = restarts_log().split("none\n", 1)[1].split("\nend of")[0]
    for status, whole in ((0, True), (4, False)):                                       # the last line has systemctl's own exit status
        pc = f"""VM=x; gssh() {{ bash -c "$1"; }}
vm_state() {{ echo "system state: running"; echo "--- failed units: none"; }}
sleep() {{ echo "$1" >"{tmp_path}/slept"; }}
systemctl() {{ [[ "$*" == 'show *.service -p Id -p NRestarts -p ActiveState -p SubState' ]] && printf '{services}\\n'; return {status}; }}
cut() {{ if [[ -e "{tmp_path}/slept" ]]; then echo 301; else echo 40; fi; }}
export -f sleep systemctl cut
"""
        (tmp_path / "slept").unlink(missing_ok=True)
        subprocess.run(["bash", "-euc", f"{pc}{function}\nrestarts '{tmp_path}/restarts.txt'"], check=True)
        assert (tmp_path / "slept").read_text() == "260\n"
        j = rj.judge_restarts((tmp_path / "restarts.txt").read_text())
        assert failed(j) == ([] if whole else ["the read is whole"]), j.report()


# --- a unit of the system that failed (D-485) ------------------------------------------------------------------------------------------------------------
def recorded(stage: str) -> tuple[str, list]:
    """The log of a stage as 0.1.10's release run wrote it, with what the scripts write since then, and how it is judged."""
    build = (REPO / "evidence/M4/0.1.10/release.txt").read_text()
    name, judge = {"update": ("update-0.1.9-to-0.1.10.txt", lambda t: rj.judge_update(t, "0.1.9", "0.1.10", build)), "leave": ("leave.txt", rj.judge_leave),
                   "fallback": ("fallback.txt", lambda t: rj.judge_fallback(t, "0.1.9", "0.1.10")), "nvidia": ("nvidia-open.txt", lambda t: rj.judge_nvidia(t, "0.1.10", build)),
                   "restarts": ("restarts.txt", rj.judge_restarts)}[stage]
    log = (REPO / "evidence/M5/0.1.10" / name).read_text()
    return {"nvidia": log + "--- update rule: in force\n", "restarts": UP + log + "end of the services: exit 0\n"}.get(stage, log), judge


@pytest.mark.parametrize("stage, starts", [("update", ["after update", "rolled back", "rolled forward"]), ("fallback", ["after"]), ("leave", ["stock Bazzite", "back"]),
                                           ("restarts", ["after five minutes"])])
def test_a_start_with_a_failed_unit_fails_its_stage(stage, starts):
    log, judge = recorded(stage)
    assert failed(judge(log)) == [] and log.count("; system state: running\n") == len(starts)
    all_of_them = sorted(f"{s}: no service failed" for s in starts)
    named = "degraded\n--- failed units: tgos-update-rule.service nvidia-cdi-refresh.service\ntgos-update-rule.service: Failed with result 'exit-code'."
    for state in ("degraded", "maintenance", "starting", "", "ssh: connect to host 127.0.0.1 port 2222: Connection refused", named, "running\n--- failed units: NOT READ",
                  "degraded\n--- failed units: none", "running\n--- failed units: tgos-update-rule.service"):
        broken = re.sub(r"system state: running\n(--- failed units: none\n)?", lambda _: f"system state: {state}\n", log)
        assert sorted(failed(judge(broken))) == all_of_them, state
    assert "failed: nvidia-cdi-refresh.service tgos-update-rule.service" in judge(log.replace("system state: running", f"system state: {named}")).report()
    assert sorted(failed(judge(re.sub(r"^.*system state: running\n", "", log, flags=re.M)))) == all_of_them                     # nobody asked
    first = log.index("system state: running")
    assert len(failed(judge(log[:first] + "system state: degraded" + log[first + len("system state: running"):]))) == 1         # one start of several is enough


def test_the_nvidia_image_may_have_the_two_failed_units_of_a_vm_without_a_card_and_no_other():
    log, judge = recorded("nvidia")
    both = "nvidia-cdi-refresh.path nvidia-cdi-refresh.service"
    line = f"--- failed units (this VM has no NVIDIA card): {both} \n"
    assert judge(log).ok and line in log and "system state: degraded" in log
    assert failed(judge(log.replace(line, ""))) == ["NVIDIA image: no service failed"]
    j = judge(log.replace(both, both + " greenboot-healthcheck.service"))                   # as the edge-case search tried it
    assert failed(j) == ["NVIDIA image: no service failed"] and "degraded, failed: greenboot-healthcheck.service" in j.report()
    for units in ("tgos-update-rule.service", "", "none"):
        assert failed(judge(log.replace(both, units))) == ["NVIDIA image: no service failed"], units
    assert judge(log.replace("system state: degraded", "system state: running")).ok          # 0.1.7: the units failed a moment after the question
    assert judge(log.replace("system state: degraded", "system state: running").replace(both, "none")).ok
    for rule in ("MISSING", "none in this version", "Traceback (most recent call last):"):
        assert failed(judge(log.replace("update rule: in force", f"update rule: {rule}"))) == ["NVIDIA image: updates accepted only with TGOS's signature"]


def test_a_service_that_systemd_gave_up_is_no_running_system(tmp_path, capsys):
    """`systemctl show` of 0.1.10 with ActiveState=failed for nine services passed (D-485)."""
    given_up = restarts_log(slow=[("nvidia-cdi-refresh.service", 5, "failed", "failed")]).replace("system state: running\n--- failed units: none", "system state: degraded\n--- failed units: nvidia-cdi-refresh.path nvidia-cdi-refresh.service")
    assert failed(rj.judge_restarts(restarts_log(slow=[("a.service", 0, "failed", "failed")]))) == ["after five minutes: no service failed"]
    assert failed(rj.judge_restarts(given_up)) == ["after five minutes: no service failed", "no service was started again more than 2 times"]
    assert rj.judge_restarts(given_up, rj.NO_CARD).ok
    assert "highest 1; and as in every VM without a card: nvidia-cdi-refresh.service (5 times), then given up" in rj.judge_restarts(given_up, rj.NO_CARD).report()
    cut_off = re.sub(r"--- failed units: .*\n", "", given_up)                            # `systemctl show` names services only: a mount that failed would not be seen
    assert failed(rj.judge_restarts(cut_off, rj.NO_CARD)) == ["after five minutes: no service failed"]
    still = given_up.replace("ActiveState=failed\nSubState=failed", "ActiveState=activating\nSubState=auto-restart")            # it may fail, but not forever
    assert failed(rj.judge_restarts(still, rj.NO_CARD))[-1] == "no service that was started again is still waiting for its next try or starting"
    (tmp_path / "restarts.txt").write_text(given_up)
    assert [rj.main(["restarts", str(tmp_path / "restarts.txt"), *more]) for more in ([], ["--nvidia"])] == [1, 0]


def lib(tmp_path, call: str, **programs: str) -> str:
    """A function of lab/lib.sh, whose VM is this machine with `programs` in the place of its own."""
    (tmp_path / "lab").mkdir(exist_ok=True)
    shutil.copy(REPO / "lab/lib.sh", tmp_path / "lab")
    for path, script in {"lab/vm-ssh.sh": 'shift; exec bash -c "$*"', "bin/sudo": 'exec "$@"', **{f"bin/{n}": t for n, t in programs.items()}}.items():
        (tmp_path / path).parent.mkdir(exist_ok=True)
        (tmp_path / path).write_text("#!/bin/bash\n" + script + "\n")
        (tmp_path / path).chmod(0o755)
    return subprocess.run(["bash", "-c", f'. "{tmp_path}/lab/lib.sh"; PATH="{tmp_path}/bin:$PATH"; {call}'], capture_output=True, text=True, check=True).stdout


def test_the_lab_asks_systemd_what_the_judge_reads(tmp_path):
    units = "a.service loaded failed failed Something\nrun-b\\\\x2dc.mount    loaded failed failed Another thing\n"
    asked = lambda state, rc=0, names="": lib(tmp_path, 'echo "ssh back after 3s; $(vm_state vm)"', journalctl="printf 'one\\ntwo\\nthree\\n'",
                                              systemctl=f"case $* in 'is-system-running --wait') echo {state}; exit 1;; '--failed --no-legend --plain') printf '{names}'; exit {rc};; esac")
    first = "ssh back after 3s; system state: "
    assert asked("running") == first + "running\n--- failed units: none\n"
    assert asked("degraded", names=units) == first + "degraded\n--- failed units: a.service run-b\\x2dc.mount\na.service: two three \nrun-b\\x2dc.mount: two three \n"
    assert asked("running", rc=1) == first + "running\n--- failed units: NOT READ\n"
    for said, ok in ((asked("running"), True), (asked("degraded", names=units), False), (asked("running", rc=1), False)):
        j = rj.Judge()
        rj._up(j, "x", said)
        assert j.ok is ok
    systemctl = "case $* in 'is-system-running --wait') echo %s;; '--failed --no-legend --plain') printf '%s'; exit %s;; esac"
    for state, names, rc, said in (("running", "", 0, "clean"), ("running", "a.service loaded\n", 0, "NOT"), ("degraded", units, 0, "NOT"), ("running", "", 1, "NOT"), ("starting", "", 0, "NOT")):
        assert lib(tmp_path, "vm_up vm >/dev/null && echo clean || echo NOT", journalctl=":", systemctl=systemctl % (state, names, rc)) == said + "\n"


def test_every_start_of_the_release_test_is_asked_for():
    for script, asked in (("image-update-test.sh", ["state", "state"]), ("image-leave-test.sh", ["state"]), ("image-nvidia-test.sh", ["state"]), ("image-install-test.sh", ["state", "state"]),
                          ("release-test.sh", ["up", "state"]), ("image-runtime-checks.sh", ["up"]), ("release-all.sh", ["up", "up"])):
        code = re.sub(r"(?m)^\s*#.*|  # .*", "", (REPO / "lab" / script).read_text(encoding="utf-8"))
        assert re.findall(r"\bvm_(state|up) \"\$", code) == asked and "is-system-running --wait' ||" not in code, script
    assert "and clock and up\n" in (REPO / "lab/release-all.sh").read_text(encoding="utf-8")


# --- the NVIDIA edition of the version before, its update to this build and the way back (D-486) ----------------------------------------------------------
def nvidia_update() -> str:
    return nvidia_update_log(recorded("nvidia")[0], PUBLISHED)


def judged_nvidia_update(log: str, published: str = PUBLISHED):
    return rj.judge_nvidia_update(log, "0.1.9", "0.1.10", (REPO / "evidence/M4/0.1.10/release.txt").read_text(), published)


def test_the_nvidia_edition_is_updated_from_the_published_version_and_goes_back():
    log = nvidia_update()
    j = judged_nvidia_update(log)
    assert j.ok, j.report()
    steps = log.split("\n=================== ")
    for n, prefix in ((2, "before: "), (4, ""), (6, "rolled back: ")):
        for old, new, fact in (("nvidia-cdi-refresh.path ", "tgos-update-rule.service ", "NVIDIA image: no service failed"), ("update rule: in force", "update rule: MISSING", "NVIDIA image: updates accepted only with TGOS's signature"),
                               ("measured mode: protected", "measured mode: general", "NVIDIA image: attestation")):
            broken = "\n=================== ".join(s.replace(old, new) if i == n else s for i, s in enumerate(steps))
            assert broken != log and failed(judged_nvidia_update(broken)) == [prefix + fact.split(": ")[1] if prefix else fact], (n, fact)
    for n, facts in ((1, ["signed switch to the published image accepted"]), (3, ["signed switch to this build accepted"]), (5, ["rollback accepted"])):
        assert failed(judged_nvidia_update("\n=================== ".join(s.replace("rc=0", "rc=1") if i == n else s for i, s in enumerate(steps)))) == facts
        assert facts[0] in failed(judged_nvidia_update("\n=================== ".join(steps[:n])))                             # it stopped before
    assert not judged_nvidia_update("").ok
    assert failed(judged_nvidia_update(log.replace("Key was rejected", "").replace("No such device", "Key was rejected by service"))) == ["kernel accepted the driver's signature in Protected Gaming Mode"]


def test_the_nvidia_image_before_the_update_is_the_one_that_everybody_has():
    places = [f"{s}: the published NVIDIA image of 0.1.9" for s in ("before", "rolled back")]
    for published in ("", "sha256:" + "0" * 64):
        assert failed(judged_nvidia_update(nvidia_update(), published)) == places
    assert failed(judged_nvidia_update(nvidia_update().replace(" " + PUBLISHED[:19], ""))) == places
    desktop = nvidia_update().replace("/tgos-nvidia:0.1.9 45", "/tgos:0.1.9 45")                                                # the desktop image of that version still runs
    assert failed(judged_nvidia_update(desktop)) == places


def test_the_nvidia_script_writes_what_the_judge_reads():
    script = (REPO / "lab/image-nvidia-test.sh").read_text(encoding="utf-8")
    titles = re.findall(r'^\s*(?:restart|step) "(.+)"$', script, re.M)
    known = lambda title: title.replace("$OLD", "0.1.9").replace("$VER", "0.1.10").replace("$1", "x")
    written = {known(t) for t in titles}
    assert {t.split("] ")[1].split("\n")[0] for t in nvidia_update().split("\n=================== ")[1:]} - written == {
        "bootc switch --enforce-container-sigpolicy ghcr.io/mattgrass2001-bit/tgos-nvidia:0.1.9", "bootc switch --enforce-container-sigpolicy registry.tgos.lab:5000/tgos-nvidia:0.1.10"}
    assert "bootc switch --enforce-container-sigpolicy $1" in script and 'switch_to "$PUBLISHED:$OLD"' in script and 'switch_to "$REG/tgos-nvidia:$VER"' in script


# --- stages: step 2 of a release run, a stage of which was run again (E-286) ---------------------------------------------------------------
BUILD = "# TGOS 0.1.9 release build, 2026-12-22T16:29:45+00:00 (lab/release-build.sh; LAB registry and LAB signing key)\nRESULT: PASS\n"
# the first summary of 0.1.9 candidate 4, with the two lines about the NVIDIA image that the release test writes since D-485 and D-486: only the suite failed
FIRST = """# TGOS 0.1.9 release test on tgos-dev, stages update,fallback,runtime,suite,leave,nvidia,nvidia-update, finished 2026-12-22T18:19:14+00:00 (VIRTUAL lab)
unsigned and foreign-signed images refused: RESULT: PASS (6/6 facts)
update 0.1.8 -> 0.1.9, rollback, roll-forward: RESULT: PASS (12/12 facts)
deployment of 0.1.9 read for K-11 (updated VM): RESULT: PASS (2/2 facts)
0.1.9 does not come up: back to 0.1.8 by itself: RESULT: PASS (6/6 facts)
no service started again and again: RESULT: PASS (4/4 facts)
runtime enforcement: RESULT: PASS (every runtime check)
security suite: RESULT: FAIL (2/3 facts)
leaving TGOS: RESULT: PASS (10/10 facts)
NVIDIA-open image: RESULT: PASS (6/6 facts)
no service of the NVIDIA image started again and again: RESULT: PASS (6/6 facts)
deployment of the NVIDIA image 0.1.9 read for K-11: RESULT: PASS (2/2 facts)
NVIDIA update 0.1.8 -> 0.1.9, rollback: RESULT: PASS (22/22 facts)
RELEASE TEST: FAIL
"""


def again(stage: str, line: str, end: str = "2026-12-22T19:40:00+00:00") -> str:
    return f"# TGOS 0.1.9 release test on tgos-dev, stages {stage}, finished {end} (VIRTUAL lab)\n{line}\nRELEASE TEST: see above\n"


def began(stage: str, at: str = "2026-12-22T20:00:00+00:00") -> str:
    return f"# TGOS 0.1.9 release test on tgos-dev, stages {stage}, started {at} (VIRTUAL lab)\n"


def on_second_vm(runs: str) -> str:
    return runs.replace("test on tgos-dev,", "test on tgos-second,")


ALL = "update,fallback,runtime,suite,leave,nvidia,nvidia-update"
FALLBACK_OK = FIRST.splitlines()[4]
UPDATES = "\n".join(FIRST.splitlines()[1:5])
REST = "\n".join(FIRST.splitlines()[5:13]).replace("RESULT: FAIL (2/3 facts)", "RESULT: PASS (3/3 facts)")
SUITE_OK = again("suite", "security suite: RESULT: PASS (3/3 facts)")


def test_stages_need_the_failed_stage_to_pass_and_keep_what_passed_on_the_same_build():
    assert failed(rj.judge_stages(FIRST, BUILD, "0.1.9")) == ["stage suite: security suite"]
    j = rj.judge_stages(FIRST + SUITE_OK, BUILD, "0.1.9")
    assert j.ok, j.report()
    assert len(j.rows) == 13 and "run 2 of this stage" in j.report()


@pytest.mark.parametrize("summary,why", [
    (SUITE_OK, "stage update"),                                                                                  # the other stages never ran
    (FIRST + SUITE_OK + again("leave", "leaving TGOS: RESULT: FAIL (9/10 facts)"), "stage leave: leaving TGOS"),  # a later failure takes the pass away
    # the snapshot is made by the update stage: what ran before the last update run was on another one (the reviewer's sequence)
    (again("runtime,suite,leave,nvidia", REST, "2026-12-22T17:00:00+00:00") + again("update,fallback", UPDATES, "2026-12-22T19:00:00+00:00"), "stage suite"),
    # the suite failed, the run died after it, and only the stages after it ran again
    (FIRST + SUITE_OK + began("suite,leave") + again("leave", "leaving TGOS: RESULT: PASS (10/10 facts)", "2026-12-22T21:00:00+00:00"),
     "stage suite: security suite"),
    (FIRST + SUITE_OK + began("suite"), "stage suite: security suite"),
    (FIRST + began("suite", "2026-12-22T19:00:00+00:00") + SUITE_OK, None),                                      # begun and ended
    (began("update,fallback", "2026-12-22T17:00:00+00:00") + FIRST + SUITE_OK, None),                            # an aborted try before the whole run
    (SUITE_OK + FIRST, None),                                                                                    # the order in the file does not matter
    (FIRST + again("suite", "security suite: RESULT: PASS (3/3 facts)", "2026-12-22T18:00:00+00:00"), "stage suite: security suite"),
    (FIRST + again("suite", ""), "stage suite: security suite"),                                                 # no judgment is no pass
    (FIRST + again("suite", "security suite: RESULT: PASS (3/3 facts)\nsecurity suite: RESULT: PASS (3/3 facts)"), "stage suite: security suite"),
    (FIRST.replace("0.1.9 release test", "0.1.8 release test") + SUITE_OK, "stage nvidia"),                      # another version's run
    (FIRST.replace("T18:19:14", "T16:00:00") + SUITE_OK, "stage fallback"),                                      # before this build: other images
    # it was under way when this build ended: it had begun with other images
    (began(ALL, "2026-12-22T16:29:44+00:00") + FIRST + SUITE_OK, "stage nvidia"),
    (began(ALL, "2026-12-22T16:29:45+00:00") + FIRST + SUITE_OK, None),                                           # 0.1.10's began in the second in which the build ended
    # on another VM, whose snapshot may hold another build of this version
    (FIRST + on_second_vm(SUITE_OK), "stage suite"),
    (FIRST + began("suite", "2026-12-22T19:00:00+00:00") + on_second_vm(began("suite", "2026-12-22T19:10:00+00:00") + SUITE_OK), "stage suite"),
    (on_second_vm(FIRST + SUITE_OK), None),
    (FIRST + on_second_vm(again("fallback", FALLBACK_OK)) + SUITE_OK, None),                                     # starts from the version before, and updates by itself
    ("", "stage suite"),
])
def test_stages_count_only_the_last_run_of_each_stage_after_the_build(summary, why):
    j = rj.judge_stages(summary, BUILD, "0.1.9")
    assert (why in failed(j)) if why else j.ok, j.report()


@pytest.mark.parametrize("build", ["", BUILD.replace("0.1.9", "0.1.8"), BUILD.replace("2026-12-22T16:29:45+00:00", "today"),
                                   BUILD.replace("+00:00", "")])
def test_stages_need_the_time_of_the_build(build):
    assert failed(rj.judge_stages(FIRST + SUITE_OK, build, "0.1.9")) == ["the build of 0.1.9 has a time"]


def test_stages_know_every_result_line_of_the_release_test():
    """A result line that release-test.sh gets later must be judged here too."""
    script = (REPO / "lab" / "release-test.sh").read_text(encoding="utf-8")
    names = [n.replace("$OLD", "0.1.8").replace("$VER", "0.1.9") for n in re.findall(r'^\s+result "([^"]+)"', script, re.M)]
    known = [w for lines in rj._stage_lines("0.1.9").values() for _, w in lines]
    assert len(names) == len(known) == 12
    assert all(sum(re.fullmatch(w, n) is not None for w in known) == 1 for n in names), names
    default = re.search(r"STAGES=(\S+)$", script, re.M).group(1).split(",")
    assert default == list(rj._stage_lines("0.1.9"))


def test_the_release_test_writes_down_its_beginning_and_refuses_an_unknown_stage():
    script = (REPO / "lab" / "release-test.sh").read_text(encoding="utf-8")
    assert script.index("release test on $VM, stages $STAGES, started $(date -Is)") < script.index("if want update; then")
    for stages in ("Suite", "update, suite", "suite,", "none"):
        p = subprocess.run(["bash", str(REPO / "lab" / "release-test.sh"), "0.1.9", "--vm", "no-such-vm", "--stages", stages], capture_output=True, text=True)
        assert p.returncode != 0 and ("unknown stage" in p.stderr or "without spaces" in p.stderr), p.stderr


def test_the_command_judges_the_stages(tmp_path, capsys):
    (tmp_path / "summary.txt").write_text(FIRST + SUITE_OK)
    (tmp_path / "release.txt").write_text(BUILD)
    assert rj.main(["stages", str(tmp_path / "summary.txt"), "--to", "0.1.9", "--build", str(tmp_path / "release.txt")]) == 0
    assert capsys.readouterr().out.rstrip().endswith("RESULT: PASS (13/13 facts)")
    assert rj.main(["stages", str(tmp_path / "none.txt"), "--to", "0.1.9", "--build", str(tmp_path / "release.txt")]) == 1


# --- the release runs that are recorded (evidence/M5, evidence/M6): a stricter judge must not refuse a good one ------------------------------------------
@pytest.mark.parametrize("old, new", [("0.1.7", "0.1.8"), ("0.1.8", "0.1.9"), ("0.1.9", "0.1.10")])
def test_the_recorded_release_runs_pass(old, new):
    m5, build = REPO / "evidence/M5" / new, (REPO / "evidence/M4" / new / "release.txt").read_text()
    log = (m5 / f"update-{old}-to-{new}.txt").read_text()
    nvidia = (m5 / "nvidia-open.txt").read_text()                                       # from before the rule for updates was read there
    assert failed(rj.judge_nvidia(nvidia, new, build)) == ["NVIDIA image: updates accepted only with TGOS's signature"]
    judged = {"negative": rj.judge_negative(log), "update": rj.judge_update(log, old, new, build), "fallback": rj.judge_fallback((m5 / "fallback.txt").read_text(), old, new),
              "leave": rj.judge_leave((m5 / "leave.txt").read_text()), "nvidia": rj.judge_nvidia(nvidia + "--- update rule: in force\n", new, build),
              "suite": rj.judge_suite(suite_of(f"evidence/M6/tgos-dev-{new}/security-report.json"))}
    if new != "0.1.8":                                                                  # 0.1.8's run did not read the restarts, and nothing judged its stages together
        stages = rj.judge_stages((m5 / "summary.txt").read_text(), build, new)
        assert failed(stages) == ["stage nvidia: no restarting service", "stage nvidia-update"], stages.report()      # they are new since then
        read = (m5 / "restarts.txt").read_text()                                        # from before the read had an end mark, and before the units that failed were in it
        assert failed(rj.judge_restarts(read)) == ["the read is whole", "after five minutes: no service failed"]
        judged["restarts"] = rj.judge_restarts(UP + read + "end of the services: exit 0\n")
    assert all(j.ok for j in judged.values()), "\n".join(f"{stage}\n{j.report()}" for stage, j in judged.items() if not j.ok)
