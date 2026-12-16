"""E-255 (D-126): the kernel build options that a check's PASS takes for granted are checked in every image build.

K-2, K-3, K-4, K-5 and IO-1 (counted) and K-8 (shown) read measured words (module.sig_enforce=1, lockdown=integrity,
sysctl.kernel.kexec_load_disabled=1, lsm=...,bpf, intel_iommu=on, amd_iommu=force_isolation, nokaslr) that a kernel
built without the matching option ignores without a sound. bootfiles.KERNEL_CONFIG_CHECKS names those options;
kernel_config_problems() refuses a kernel built otherwise, so check_image_root() stops the image build and
tools/bootfiles.py add does not publish it (E-254's paths). The last tests keep the table in step with the policy code:
every CONFIG_ option that the code names is gated or has a reason not to be.
"""
from __future__ import annotations

import re
import subprocess
import sys

import pytest

from test_boot_files import ROOT, fake_root, ref  # noqa: E402
from test_kernel_config_gate import GOOD, TOOL, config_of, empty_list, problems, ADD  # noqa: E402

from tgos.policy import bootfiles  # noqa: E402

# The options and the check that takes each for granted (written out here, so the table cannot lose one unseen).
CHECKS = {
    "CONFIG_MODULE_SIG": ("y", "K-2"),
    "CONFIG_SECURITY_LOCKDOWN_LSM": ("y", "K-3"),
    "CONFIG_SECURITY_LOCKDOWN_LSM_EARLY": ("y", "K-3"),
    "CONFIG_BPF_LSM": ("y", "K-5"),
    "CONFIG_SYSCTL": ("y", "K-4"),
    "CONFIG_INTEL_IOMMU": ("y", "IO-1"),
    "CONFIG_AMD_IOMMU": ("y", "IO-1"),
    "CONFIG_RANDOMIZE_BASE": ("y", "K-8 (shown, not counted)"),
}


def test_the_table_names_these_options_and_checks():
    assert {k: v[:2] for k, v in bootfiles.KERNEL_CONFIG_CHECKS.items()} == CHECKS


def line_of(key: str) -> str:
    want = CHECKS[key][0]
    assert f"{key}={want}\n" in GOOD, key
    return f"{key}={want}"


def without(key: str, new: str) -> str:
    return GOOD.replace(line_of(key) + "\n", new + "\n" if new else "")


def test_the_published_kernels_have_every_option_a_check_takes_for_granted():
    """The fixture holds the real lines (0.1.8 and the next bases); evidence/fixes/kernel-build-facts/ has the full runs."""
    assert problems(GOOD) == []
    assert all(f"{k}={v}\n" in GOOD for k, (v, _) in CHECKS.items())


@pytest.mark.parametrize("key", sorted(CHECKS))
@pytest.mark.parametrize("change", ["not-set", "missing", "other-value"])
def test_a_kernel_without_an_option_a_check_relies_on_is_refused(key, change):
    want, check = CHECKS[key]
    new = {"not-set": f"# {key} is not set", "missing": "",
           "other-value": f"{key}=m"}[change]          # each is a bool: =m cannot be (a module would come too late)
    got = [p for p in problems(without(key, new)) if p.startswith(key + " ") or p.startswith(key + "=")]
    assert len(got) == 1 and f"{check} needs {key}={want}" in got[0] and "(D-126)" in got[0], got


def test_the_build_gate_stops_an_image_whose_kernel_lacks_the_bpf_lsm(tmp_path):
    root, entry = fake_root(tmp_path)
    config_of(root, entry).write_text(without("CONFIG_BPF_LSM", "# CONFIG_BPF_LSM is not set"))
    got = bootfiles.check_image_root(root, "tgos", ref([entry]))
    assert len(got) == 1 and "K-5 needs CONFIG_BPF_LSM=y" in got[0], got


def test_the_tool_does_not_publish_a_kernel_without_module_signing(tmp_path):
    root, entry = fake_root(tmp_path)
    config_of(root, entry).write_text(without("CONFIG_MODULE_SIG", "# CONFIG_MODULE_SIG is not set"))
    lst = empty_list(tmp_path)
    before = lst.read_bytes()
    r = subprocess.run(TOOL + ["--file", str(lst)] + ADD + ["--root", str(root)], capture_output=True, text=True)
    assert r.returncode == 1 and lst.read_bytes() == before and "K-2 needs CONFIG_MODULE_SIG=y" in r.stderr, r.stderr


# --- the table and the policy code stay in step ---------------------------------------------------------------------
_NAME = re.compile(r"(?<![A-Za-z0-9_])CONFIG_[A-Z0-9_]+")
SCANNED = sorted(p for p in (ROOT / "src/tgos").rglob("*.py") if p.name != "bootfiles.py") + sorted(
    (ROOT / "image/build").glob("*.py")) + [ROOT / "src/tgos/policy/bootfiles.py"]     # review RF-3: the build's own code


def named_in_code() -> dict[str, list[str]]:
    """Every CONFIG_ option the code names, outside bootfiles.py's own tables (its D-125 docstring included)."""
    out: dict[str, list[str]] = {}
    for p in SCANNED:
        text = p.read_text()
        if p.name == "bootfiles.py":
            text = text[:text.index("# D-125 (initrd_bypass_problems) holds only")]   # up to the tables
        for m in _NAME.finditer(text):
            out.setdefault(m.group(0), []).append(str(p.relative_to(ROOT)))
    return out


def test_every_option_the_policy_code_names_is_gated_or_has_a_reason():
    gated = (set(bootfiles.KERNEL_CONFIG_REQUIRED) | set(bootfiles.KERNEL_CONFIG_OFF) | set(bootfiles.KERNEL_CONFIG_ABSENT)
             | set(bootfiles.KERNEL_CONFIG_CHECKS))
    loose = {k: v for k, v in named_in_code().items() if k not in gated and k not in bootfiles.KERNEL_CONFIG_NOT_GATED}
    assert not loose, f"name each in KERNEL_CONFIG_CHECKS (a check takes it for granted) or KERNEL_CONFIG_NOT_GATED: {loose}"


def test_every_reason_not_to_gate_names_an_option_the_code_names():
    stale = set(bootfiles.KERNEL_CONFIG_NOT_GATED) - set(named_in_code())
    both = set(bootfiles.KERNEL_CONFIG_NOT_GATED) & set(bootfiles.KERNEL_CONFIG_CHECKS)
    assert not stale and not both, f"not named in the code: {stale}; gated and not gated: {both}"


def test_the_scan_sees_the_options_the_checks_name():
    """A control: the scan finds names in checks.py, cmdline.py and measured.py, so an empty result above means something."""
    named = named_in_code()
    assert {"CONFIG_BPF_LSM", "CONFIG_RANDOMIZE_BASE", "CONFIG_IMA_DEFAULT_HASH", "CONFIG_GART_IOMMU",
            "CONFIG_INTEL_IOMMU_DEFAULT_ON"} <= set(named), named
