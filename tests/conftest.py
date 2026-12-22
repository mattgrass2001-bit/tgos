"""Shared test scaffolding.

K-10 (D-106) asks that a TGOS Protected Gaming Mode boot runs the kernel and the initrd of a published TGOS release
(data/reference/boot-files.json). Most verdict tests build their honest protected boot from the genuine Fedora 45 GRUB
vectors (tests/vectors/fc45-*: Fedora's own kernel with TGOS's protected command line), which no TGOS release ships. So
that those tests keep judging what they were written for, the fixture below adds the Fedora vectors' kernel and initrd to
the list that the policy reads, as a test-only entry. It never touches the file, and an explicit `wk.bootfiles` is kept.
The tests of K-10 itself (tests/test_boot_files.py) use the real list only: they carry the mark `real_boot_files`. Every
test runs as if the machine were no ostree system, so a TGOS PC's installed lists never count.
"""
from __future__ import annotations

import os
from pathlib import Path

import pytest

from tgos.eventlog import tcg
from tgos.policy import bootfiles, measured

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
                                           initrd_sha256=(pcr9[-1],), releases=("test only",)))
    return bootfiles.BootFilesList(entries, "the Fedora test vectors (tests/conftest.py, test only)")


FEDORA_VECTOR_KERNELS = _fedora_vector_entries()


@pytest.fixture(autouse=True)
def _umask_ends_with_the_test():
    """A program that a test runs in this process may set its umask (lab/suite/physical_restarts.py: 077). Left behind, it changes the
    modes of the files that later tests look at, in whichever test ran next in the same process (E-324)."""
    before = os.umask(0o022)
    yield
    os.umask(before)


def pytest_configure(config):
    config.addinivalue_line("markers", "real_boot_files: K-10 reads only data/reference/boot-files.json")


@pytest.fixture(autouse=True)
def _fedora_vector_kernels_count_as_published(request, monkeypatch, tmp_path_factory):
    # The unit tests also run on the development PC, which runs TGOS: its installed deployments' lists must not count
    # here (review RB-4). A test that wants an ostree system sets these itself.
    monkeypatch.setattr(bootfiles, "OSTREE_BOOTED", tmp_path_factory.getbasetemp() / "not-an-ostree-boot")
    if request.node.get_closest_marker("real_boot_files"):
        return
    real = bootfiles.boot_files_for

    def with_fedora_vectors(wk):
        listed = real(wk)
        if isinstance(getattr(wk, "bootfiles", None), bootfiles.BootFilesList):
            return listed
        return bootfiles.BootFilesList.union([listed, FEDORA_VECTOR_KERNELS])
    monkeypatch.setattr(bootfiles, "boot_files_for", with_fedora_vectors)
