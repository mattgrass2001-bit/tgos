"""tools/hw-support.py: does an image have the driver and the firmware for every device of a PC? (hand-off, E-061)"""
import importlib.util
import json
import os
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("hw_support", REPO / "tools" / "hw-support.py")
hw = importlib.util.module_from_spec(spec)
spec.loader.exec_module(hw)

GPU = {"bus": "pci", "vendor": "1002", "device": "7550", "subvendor": "1458", "subdevice": "2424", "class": "030000", "name": "RX 9070 XT"}
WIFI = {"bus": "pci", "vendor": "10EC", "device": "8922", "subvendor": "10EC", "subdevice": "8922", "class": "028000", "name": "RTL8922AE"}
BROADCOM = {"bus": "pci", "vendor": "14E4", "device": "43A0", "subvendor": "14E4", "subdevice": "0001", "class": "028000", "name": "a Broadcom card"}
BRIDGE = {"bus": "pci", "vendor": "8086", "device": "7D1A", "subvendor": "1458", "subdevice": "5000", "class": "060000", "name": "host bridge"}
TPM = {"bus": "acpi", "hid": "MSFT0101", "name": "TPM 2.0"}
DECLARED = {"amdgpu": ["amdgpu/gc_12_0_1_me.bin", "amdgpu/psp_14_0_3_sos.bin", "amdgpu/gc_11_0_0_me.bin"],
            "rtw89_8922ae": [], "rtw89_8922a": ["rtw89/rtw8922a_fw-4.bin", "rtw89/rtw8852b_fw.bin"]}
DEPENDS = {"rtw89_8922ae": ["rtw89_8922a", "rtw89_pci"]}  # as hw.modinfo returns them: split at the commas
FIRMWARE = ["amdgpu/gc_12_0_1_me.bin.xz", "amdgpu/psp_14_0_3_sos.bin.zst", "rtw89/rtw8922a_fw-4.bin"]


def image(tmp_path, monkeypatch, firmware, config="CONFIG_TCG_TPM=y\nCONFIG_TCG_TIS=y\nCONFIG_TCG_CRB=y\n", blacklist=""):
    k = tmp_path / "usr/lib/modules/7.3.5-test"
    k.mkdir(parents=True)
    (k / "modules.alias").write_text("alias pci:v00001002d00007550sv*sd*bc*sc*i* amdgpu\n"
                                     "alias pci:v000010ECd00008922sv*sd*bc*sc*i* rtw89_8922ae\n"
                                     "alias pci:v*d*sv*sd*bc02sc80i* wl\n")
    (k / "modules.builtin.modinfo").write_bytes(b"tpm_tis.alias=acpi*:MSFT0101:*\0tpm_tis.license=GPL\0")
    (k / "config").write_text(config)
    if blacklist:
        (tmp_path / "etc/modprobe.d").mkdir(parents=True)
        (tmp_path / "etc/modprobe.d/default-disable-broadcom-wl.conf").write_text(blacklist)
    for f in firmware:
        p = tmp_path / "usr/lib/firmware" / f
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"x")
    monkeypatch.setattr(hw, "modinfo", lambda kver, root, m, field: (DECLARED if field == "firmware" else DEPENDS).get(m, []))
    monkeypatch.setattr(hw, "mesa", lambda root: [("RADV, 64-bit (Vulkan, AMD)", "usr/lib64/libvulkan_radeon.so, knows gfx1201 (RX 9070 XT): yes")])
    return tmp_path


def run(tmp_path, monkeypatch, capsys, devices, firmware, **kw):
    root = image(tmp_path, monkeypatch, firmware, **kw)
    (tmp_path / "devices.json").write_text(json.dumps(devices))
    monkeypatch.setattr("sys.argv", ["hw-support.py", str(tmp_path / "devices.json"), "--root", str(root)])
    rc = hw.main()
    return rc, capsys.readouterr().out


def test_the_modalias_is_the_one_the_kernel_builds():
    assert hw.modalias_of(GPU) == "pci:v00001002d00007550sv00001458sd00002424bc03sc00i00"
    assert hw.modalias_of(TPM) == "acpi:MSFT0101:"
    assert hw.modalias_of({"bus": "usb", "vendor": "0bda", "device": "8922", "class": "E00101"}) == "usb:v0BDAp8922d0000dcE0dsc01dp01icE0isc01ip01in00"
    assert hw.modalias_of({"bus": "pci", "modalias": "pci:v1"}) == "pci:v1"  # from /sys, as it is


def test_every_device_with_driver_and_firmware_passes(tmp_path, monkeypatch, capsys):
    rc, out = run(tmp_path, monkeypatch, capsys, [GPU, WIFI, BRIDGE, TPM], FIRMWARE)
    assert rc == 0 and out.rstrip().endswith("the firmware this PC's chips need is present")
    assert "driver (alias match): rtw89_8922ae, wl" in out and "firmware (rtw89_8922a): rtw89/rtw8922a_fw-4.bin: present" in out  # through the dependency
    assert "gc_11_0_0" not in out and "rtw8852b" not in out  # only this PC's chips
    assert "driver (alias match): tpm_tis (built in)" in out and "CONFIG_TCG_CRB=y" in out and "nothing to drive" in out


def test_missing_firmware_and_a_missing_driver_are_problems(tmp_path, monkeypatch, capsys):
    unknown = dict(GPU, device="7551", name="a GPU without a driver")
    rc, out = run(tmp_path, monkeypatch, capsys, [GPU, WIFI, unknown], ["amdgpu/gc_12_0_1_me.bin", "rtw89/rtw8922a_fw-4.bin"])
    assert rc == 1 and "RESULT: PROBLEMS" in out
    assert "  - RX 9070 XT: firmware amdgpu/psp_14_0_3_sos.bin missing" in out
    assert "  - a GPU without a driver: no driver" in out


def test_a_pattern_that_matches_nothing_is_reported(tmp_path, monkeypatch, capsys):
    """A wrong chip name in CHIP_FIRMWARE would otherwise check nothing and pass."""
    monkeypatch.setitem(hw.CHIP_FIRMWARE, "amdgpu", r"^amdgpu/gc_99_")
    rc, out = run(tmp_path, monkeypatch, capsys, [GPU], [])
    assert rc == 1 and "the firmware pattern for amdgpu matched no declared file" in out


def test_a_blacklisted_driver_does_not_count(tmp_path, monkeypatch, capsys):
    """Bazzite blacklists Broadcom's wl, which matches every 'other network controller' by class."""
    rc, out = run(tmp_path, monkeypatch, capsys, [WIFI, BROADCOM], FIRMWARE, blacklist="# off by default\nblacklist wl\n")
    assert "driver (alias match): rtw89_8922ae, wl (blacklisted)" in out
    assert rc == 1 and "  - a Broadcom card: only blacklisted drivers" in out and "RTL8922AE: only" not in out


def test_a_kernel_without_tpm_crb_fails_the_tpm(tmp_path, monkeypatch, capsys):
    """tpm_tis's alias would match, but tpm_tis refuses firmware TPMs with the CRB interface, such as Intel PTT."""
    rc, out = run(tmp_path, monkeypatch, capsys, [TPM], [], config="CONFIG_TCG_TPM=y\nCONFIG_TCG_TIS=y\n# CONFIG_TCG_CRB is not set\n")
    assert rc == 1 and "TPM 2.0: the kernel has no tpm_crb (CONFIG_TCG_CRB)" in out


def sysfs(tmp_path):
    """A small /sys: the GPU with amdgpu bound, the Wi-Fi card without a driver, the TPM with tpm_crb_acpi (a platform driver)."""
    s = tmp_path / "sys"
    try:
        for addr, ma, drv in (("0000:03:00.0", hw.modalias_of(GPU), "amdgpu"), ("0000:05:00.0", hw.modalias_of(WIFI), None)):
            d = s / "bus/pci/devices" / addr
            d.mkdir(parents=True)
            (d / "modalias").write_text(ma + "\n")
            if drv:
                os.symlink(f"../../../bus/pci/drivers/{drv}", d / "driver")
        t = s / "devices/platform/MSFT0101:00"
        t.mkdir(parents=True)
        (t / "modalias").write_text("acpi:MSFT0101:\n")
        os.symlink("../../../bus/platform/drivers/tpm_crb_acpi", t / "driver")
        (s / "class/tpm/tpm0").mkdir(parents=True)
        os.symlink(str(t), s / "class/tpm/tpm0/device")
    except OSError:
        pytest.skip("symbolic links are not available here")
    return s


def test_on_the_pc_a_driver_must_be_bound(tmp_path, monkeypatch, capsys):
    """--this-system: an alias match is not enough; the essential device needs a driver that took it (sysfs)."""
    s = sysfs(tmp_path)
    root = image(tmp_path / "img", monkeypatch, FIRMWARE)
    monkeypatch.setattr("sys.argv", ["hw-support.py", "--this-system", "--root", str(root), "--sysfs", str(s)])
    rc = hw.main()
    out = capsys.readouterr().out
    assert "(driver bound on this PC: amdgpu)" in out and "(driver bound on this PC: tpm_crb_acpi)" in out
    assert rc == 1 and "  - 0000:05:00.0: no driver bound to it on this PC" in out
    assert "0000:03:00.0: no driver bound" not in out and "TPM 2.0 (tpm0): no driver bound" not in out
