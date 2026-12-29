"""Shared test scaffolding.

K-10 (D-106) asks that a TGOS Protected Gaming Mode boot runs the kernel and the initrd of a published TGOS release
(data/reference/boot-files.json). Most verdict tests build their honest protected boot from the genuine Fedora 45 GRUB
vectors (tests/vectors/fc45-*: Fedora's own kernel with TGOS's protected command line), which no TGOS release ships. So
that those tests keep judging what they were written for, the fixture below adds the Fedora vectors' kernel and initrd to
the list that the policy reads, as a test-only entry. Those initrds record no security state, so the entry carries the
exception for the PC's own report (D-331, `report_refusal`), with a day that no test reaches. It never touches the file, and an explicit `wk.bootfiles` is kept.
The tests of K-10 itself (tests/test_boot_files.py) use the real list only: they carry the mark `real_boot_files`. Every
test runs as if the machine were no ostree system, so a TGOS PC's installed lists never count, and as if today were
TODAY, so that no result depends on the day of the run (refusal.py). A test of another day sets `EvalContext.today`.

The vectors were all recorded in virtual machines, and their logs say so: the firmware names itself (VIRT-1, D-355). Most verdict
tests use them in place of a real PC's log, so the second fixture turns that one sign off. The tests of the sign itself
(tests/test_virtual_signs.py) carry the mark `real_firmware_signs`.
"""
from __future__ import annotations

import datetime
import os
from pathlib import Path

import pytest

from tgos.dashboard import notice
from tgos.eventlog import tcg
from tgos.policy import bootfiles, measured, refusal, virtual

TODAY = datetime.date(2026, 12, 23)
NEVER_REFUSED = refusal.Refusal(datetime.date(2999, 1, 1), "0.1.9", datetime.date(2026, 12, 22))
VECTORS = Path(__file__).resolve().parent / "vectors"


def _fedora_vector_entries() -> bootfiles.BootFilesList:
    entries = []
    for vm in ("fc45-generic", "fc45-mokmanager", "fc45-mokpolicy"):
        mb = measured.interpret(tcg.parse((VECTORS / vm / "eventlog.bin").read_bytes()))
        path = measured.tgos_boot_path(mb, measured.default_shim_allowlist())
        pcr9 = [d for _, d in mb.pcr9_digests]
        if path.kernel is None or len(pcr9) < 2:
            continue
        entries.append(bootfiles.BootFiles(image="test-fedora-vector", kernel_version=vm,
                                           vmlinuz_sha256=pcr9[-2], vmlinuz_authenticode_sha256=path.kernel.sha256,
                                           initrd_sha256=(pcr9[-1],), releases=("test only",),
                                           report_refusal=NEVER_REFUSED))
    return bootfiles.BootFilesList(entries, "the Fedora test vectors (tests/conftest.py, test only)")


FEDORA_VECTOR_KERNELS = _fedora_vector_entries()


def _own_notes() -> dict[str, int]:
    """When each file in the folders in which TGOS's programs keep their notes was written."""
    at = {}
    for top in ("/var/lib/tgos", "/run/tgos"):
        for folder, _, names in os.walk(top):
            for path in (folder, *(os.path.join(folder, n) for n in names)):
                try:
                    at[path] = os.lstat(path).st_mtime_ns
                except OSError:                             # gone meanwhile
                    continue
    return at


@pytest.fixture(autouse=True)
def _the_machines_own_notes_stay():
    """A program under test keeps its notes in a folder of the test. One that wrote to the machine's own folder changed the result of other tests, on that machine only (found on 2026-12-28). Not looked at on a TGOS PC,
    whose own services write there."""
    if os.path.exists("/run/ostree-booted"):
        yield
        return
    before = _own_notes()
    yield
    after = _own_notes()
    changed = sorted(p for p in before.keys() | after.keys() if before.get(p) != after.get(p))
    assert not changed, f"the test wrote to this machine's own notes: {', '.join(changed)}. Give the program under test a folder of the test's own."


@pytest.fixture(autouse=True)
def _umask_ends_with_the_test():
    """A program that a test runs in this process may set its umask (lab/suite/physical_restarts.py: 077). Left behind, it changes the
    modes of the files that later tests look at, in whichever test ran next in the same process (E-324)."""
    before = os.umask(0o022)
    yield
    os.umask(before)


@pytest.fixture(autouse=True)
def _no_notice_has_waited_yet(monkeypatch):
    """A program counts how long its one notice waited behind a locked screen. The tests share one process, and the time that one test's notices had waited made the notices of a later test too old (E-985)."""
    monkeypatch.setattr(notice, "away", [0.0])


def pytest_configure(config):
    config.addinivalue_line("markers", "real_boot_files: K-10 reads only data/reference/boot-files.json")
    config.addinivalue_line("markers", "real_firmware_signs: a log of virtual firmware counts as one, also a test vector's (D-355)")


@pytest.fixture(autouse=True)
def _vector_logs_stand_for_real_pcs(request, monkeypatch):
    if not request.node.get_closest_marker("real_firmware_signs"):
        monkeypatch.setattr(virtual, "firmware", lambda log: "")


@pytest.fixture(autouse=True)
def _fedora_vector_kernels_count_as_published(request, monkeypatch, tmp_path_factory):
    # The unit tests also run on the development PC, which runs TGOS: its installed deployments' lists must not count
    # here (review RB-4). A test that wants an ostree system sets these itself.
    monkeypatch.setattr(bootfiles, "OSTREE_BOOTED", tmp_path_factory.getbasetemp() / "not-an-ostree-boot")
    monkeypatch.setattr(refusal, "utc_today", lambda: TODAY)
    if request.node.get_closest_marker("real_boot_files"):
        return
    real = bootfiles.boot_files_for

    def with_fedora_vectors(wk):
        listed = real(wk)
        if isinstance(getattr(wk, "bootfiles", None), bootfiles.BootFilesList):
            return listed
        return bootfiles.BootFilesList.union([listed, FEDORA_VECTOR_KERNELS])
    monkeypatch.setattr(bootfiles, "boot_files_for", with_fedora_vectors)
