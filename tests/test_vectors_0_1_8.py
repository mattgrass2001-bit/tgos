"""The genuine boot vectors of 0.1.8's kernel 7.3.6-ogc4.1 in tests/vectors (KI-28, roadmap task 2, E-214).

tests/vectors/tgos-0.1.8-protected and tgos-0.1.8-general are byte-for-byte copies of what the release run of 0.1.8 captured
(evidence/M5/0.1.8/handoff-8c/vectors-7.3.6/tgos-dev-protected and -general: VM tgos-dev at the snapshot
m6-protected-0.1.8, 45.20261207-tgos.0.1.8, OVMF + swtpm, lab/guest/capture-vectors.sh). The 0.1.1 vectors
(tgos-dev-protected and -general, kernel 7.3.5) stay, so that the older tests keep their numbers.

Which tests read them: every test that walks tests/vectors (test_vectors_core.py, test_audit_verifier.py, the quote tests of
test_protocol_hardening.py, the dbx tests of test_secure_boot_dbx.py), and the end-to-end verdicts that name them
(test_protocol_hardening.py, test_policy_honesty.py, test_bootpath_anchor.py, test_verdict_r4.py, test_round4_protocol.py),
K-10 (test_boot_files.py) and the key entry's PCR 8 lines (test_bootentries.py). Older tests that change one event of a
genuine log still start from the 0.1.1 vector only (test_bootpath_r4.py, test_dbx_verdict.py, test_audit_policy.py and
others).

What the 0.1.8 cases show is measured boot: the capture has no report of the agent, so PM-2 is n/a, and no IOMMU facts, so
the protected boot's met_on_virtual_tpm rests on what the log and the quote prove. The end-to-end verdict tests re-sign the
vector's PCRs with a software TPM of the test (SimTPM); the genuine quote's own signature is checked by the tests that walk
tests/vectors (test_vectors_core.py, test_audit_verifier.py) and by test_protocol_hardening.py. Everything here is VIRTUAL.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from tgos.eventlog import tcg

ROOT = Path(__file__).resolve().parents[1]
VEC = ROOT / "tests" / "vectors"
CAPTURE = ROOT / "evidence" / "M5" / "0.1.8" / "handoff-8c" / "vectors-7.3.6"
KERNEL = "7.3.6-ogc4.1.fc45.x86_64"
MODES = ("protected", "general")


def files(d: Path) -> dict[str, bytes]:
    return {str(f.relative_to(d)): f.read_bytes() for f in sorted(d.rglob("*")) if f.is_file()}


@pytest.mark.parametrize("mode", MODES)
def test_the_copies_are_the_release_runs_capture(mode):
    copy, capture = files(VEC / f"tgos-0.1.8-{mode}"), files(CAPTURE / f"tgos-dev-{mode}")
    assert len(capture) == 22 + 29 and copy == capture       # 22 files, and 29 UEFI variables in mok/


@pytest.mark.parametrize("mode", MODES)
def test_the_vectors_are_a_7_3_6_boot_in_their_mode_with_a_verified_quote(mode):
    d = VEC / f"tgos-0.1.8-{mode}"
    kernel, proc_cmdline = (d / "runtime.txt").read_text().splitlines()[:2]
    assert kernel == KERNEL and (d / "checkquote.result").read_text().strip() == "ok"
    log = tcg.parse((d / "eventlog.bin").read_bytes())
    measured = [e.data for e in log.by_pcr(8) if e.data.startswith(b"kernel_cmdline: ")]
    assert len(measured) == 1 and f"/vmlinuz-{KERNEL} ".encode() in measured[0]
    line = measured[0].removeprefix(b"kernel_cmdline: ").rstrip(b"\x00").decode().split()
    assert line == proc_cmdline.removeprefix("BOOT_IMAGE=").split()           # /proc/cmdline is what GRUB measured
    assert f"tgos.mode={mode}" in line
    # the base's 10-bazzite-plymouth.toml adds `quiet rhgb` to every line since the 0.1.8 base (KI-25); the 0.1.1 vector
    # has neither, so these vectors are the genuine boots on which K-6 lets both words through
    assert {"quiet", "rhgb"} <= set(line)


def test_the_verdict_tests_name_both_0_1_8_vectors():
    """The parametrizations that filter by a list (review RV18-3) still carry the two vectors."""
    import test_protocol_hardening as ph

    names = {"tgos-0.1.8-protected", "tgos-0.1.8-general"}
    assert names <= set(ph.GENUINE) and names <= set(ph.EXPECTED_VERDICT)
    assert all((VEC / n / f).exists() for n in names for f in ("eventlog.bin", "ima.bin", "runtime.txt", "quote.msg"))


def test_the_0_1_8_protected_line_adds_only_the_bases_quiet_rhgb_to_0_1_1s():
    """Apart from the kernel, the disk ids and the deployment's path, the protected line of 0.1.8 is 0.1.1's with `quiet rhgb`."""
    def words(vm: str) -> list[str]:
        line = (VEC / vm / "runtime.txt").read_text().splitlines()[1].split()
        return [w for w in line if not w.startswith(("BOOT_IMAGE=", "root=UUID=", "boot=UUID=", "ostree="))]

    old, new = words("tgos-dev-protected"), words("tgos-0.1.8-protected")
    assert [w for w in new if w not in old] == ["quiet", "rhgb"] and [w for w in old if w not in new] == []
