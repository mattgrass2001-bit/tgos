"""Q2: honest PCs. The word comes from the initrd's own script on a made-up /sys, the report from the agent's own collector
on the same /sys (or on the /sys as it is later, `later`). Prints one line per PC: verdict and IO-1/K-2..K-5."""
import json, sys, tempfile, shutil
from pathlib import Path
from h import *
import test_pin_initrd_scripts as S
import test_posture as P
from tgos.status import collectors
K73, K74 = "7.3.6-ogc4.1.fc45.x86_64", "7.4.0-ogc5.1.fc45.x86_64"
NIC = {"address": "0000:03:00.0", "vendor": "0x8086\n", "class": "0x020000\n", "bridge": ("0000:00:1c.0", "0x8086\n"), "iommu": "dmar0", "driver": "e1000e", "drm": False}
AUDIO = {"address": "0000:c4:00.1", "class": "0x040300\n", "driver": "snd_hda_intel", "drm": False}
PSP = {"address": "0000:c4:00.2", "vendor": "0x1022\n", "class": "0x108000\n", "driver": "ccp", "drm": False}
G = S.APU_GPU
def make(d, sysk, prock, table):
    d.mkdir()
    s = S.fake_sys(d, **sysk)
    p = S.fake_proc(d, **prock)
    (d / "sys").symlink_to(s)
    (s / "firmware/acpi/tables").mkdir(parents=True)
    if table: (s / f"firmware/acpi/tables/{table}").write_bytes(b"x")
    return s, p
def pc(name, sysk, prock=None, table="DMAR", later=None, chassis=3, **kw):
    prock = dict(prock or {})
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        s, p = make(t / "a", sysk, prock, table)
        rc, calls = S.run(t / "a", "tgos-measure-deployment.sh", P.PROTECTED_LINE, tpm2=True, sys_=s, sysroot=S.fake_sysroot(t / "a"), proc=p, keep_posture=True)
        assert rc == 0, calls
        w = calls[0]
        root = t / "a"
        if later is not None:
            make(t / "b", {**sysk, **later}, prock, table); root = t / "b"
        rt = collectors.collect_runtime(str(root))
    keep = {k: getattr(rt, k) for k in ("kernel_release", "lockdown", "lsm", "sig_enforce", "kexec_load_disabled", "iommu_groups", "iommu_domain_types", "iommu_group_devices", "dmar_or_ivrs_present", "cpu_vendor")}
    keep["cpu_flags"] = ["smep", "smap", "umip"] + rt.cpu_flags
    keep["chassis_type"] = chassis
    out = {}
    for mode in ("remote", "local"):
        by, v, _ = ap(["enter-initrd", w, T.PIN, "leave-initrd", "sysinit", "ready"], mode=mode, rt=keep, **kw)
        out[mode] = [v["state"], v["failing"], v["unverified"], {n: [by[n].status, by[n].basis] for n in STATES}, by["K-13"].status]
    print(json.dumps([name, out, w[w.index("iommus"):]]))
D = ("DMA\n",) * 4
pc("Intel desktop", {}, )
pc("Intel, one identity NIC (honestly reported)", {"groups": ("DMA\n", "identity\n"), "members": {1: [NIC]}})
pc("Intel, VT-d off", {"iommus": 0, "groups": (), "pci": ((False, "0x030000\n"), (False, "0x020000\n"))}, table=None)
pc("AMD desktop, IOMMU function and host bridge without a group", {"groups": D, "pci": ((False, "0x080600\n"), (False, "0x060000\n"), (True, "0x030000\n"))}, table="IVRS")
pc("AMD APU, 7.3 (GPU translated)", {"groups": D, "members": {1: [G]}}, table="IVRS")
pc("AMD APU, 7.4, card registered", {"groups": ("DMA\n", "identity\n"), "members": {1: [G]}}, {"osrelease": K74+"\n"}, table="IVRS")
pc("AMD APU, 7.4, no driver in the initrd, amdgpu later", {"groups": ("DMA\n", "identity\n"), "members": {1: [{**G, "driver": None, "drm": False}]}}, {"osrelease": K74+"\n"}, table="IVRS", later={"members": {1: [G]}})
pc("AMD APU, 7.4, GPU shares its group with audio", {"groups": ("DMA\n", "identity\n"), "members": {1: [G, AUDIO]}}, {"osrelease": K74+"\n"}, table="IVRS")
pc("AMD APU, 7.4, GPU shares its group with audio and PSP", {"groups": ("DMA\n", "identity\n"), "members": {1: [G, AUDIO, PSP]}}, {"osrelease": K74+"\n"}, table="IVRS")
pc("AMD APU, 7.4, sme CPU flag", {"groups": ("DMA\n", "identity\n"), "members": {1: [G]}}, {"osrelease": K74+"\n", "cpuinfo": S.CPUINFO.format(flags="svm sme smep")}, table="IVRS")
pc("AMD APU, 7.4, simple-framebuffer took it: other driver in the initrd, amdgpu later", {"groups": ("DMA\n", "identity\n"), "members": {1: [{**G, "driver": "bochs-drm", "drm": True}]}}, {"osrelease": K74+"\n"}, table="IVRS", later={"members": {1: [G]}})
pc("handheld (Van Gogh, 7.4) remote not exempt", {"groups": ("DMA\n", "identity\n"), "members": {1: [G]}}, {"osrelease": K74+"\n"}, table="IVRS", chassis=11)
pc("handheld exempt by policy, IOMMU off", {"iommus": 0, "groups": (), "pci": ((False, "0x030000\n"),)}, table=None, chassis=11, treat_as_handheld=True)
pc("handheld, IOMMU off, not exempt remotely", {"iommus": 0, "groups": (), "pci": ((False, "0x030000\n"),)}, table=None, chassis=11)
pc("Thunderbolt NIC without a group in the initrd", {"groups": D, "pci": ((True, "0x030000\n"), (False, "0x020000\n"))})
pc("VMD bridge children without a group", {"groups": D, "pci": ((True, "0x030000\n"), (False, "0x010802\n"))})
pc("NVMe behind VMD appears later", {"groups": D}, later={"groups": D + ("DMA\n",)})
pc("lazy flushing", {"groups": ("DMA-FQ\n",) * 4})
pc("groups not there yet in the initrd (none), later there", {"iommus": 1, "groups": ()}, later={"groups": D})
pc("a group of type unknown in the initrd, DMA later", {"groups": ("DMA\n", "unknown\n")}, later={"groups": ("DMA\n", "DMA\n")})
pc("VM without an IOMMU", {"iommus": 0, "groups": (), "pci": tuple((False, f"0x{c}00\n") for c in ("0600", "0601", "0300", "0200", "0100", "0780", "0c03"))}, table=None)
