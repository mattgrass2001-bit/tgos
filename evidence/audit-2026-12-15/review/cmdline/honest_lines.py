"""K-6 on honest command lines (Fedora/Bazzite/TGOS words, quoted values in their GRUB forms): old code (e091fe0) vs new.
Prints every line whose findings differ. Run from the review tree with PYTHONPATH=src."""
import importlib.util, sys
sys.path.insert(0, "tests")
from tgos.policy import cmdline as new
spec = importlib.util.spec_from_file_location("cmdline_old", "evidence/audit-2026-12-15/review/cmdline/old/cmdline_old.py")
old = importlib.util.module_from_spec(spec); sys.modules["cmdline_old"] = old; spec.loader.exec_module(old)
from test_cmdline_semantics import STOCK_ARGV, PROTECTED, grub_cmdline, without

BAZZITE = ("rhgb quiet root=UUID=0f0f0f0f-0000-4000-8000-000000000000 rootflags=subvol=root rw "
           "ostree=/ostree/boot.1/default/abc/0 bluetooth.disable_ertm=1 preempt=full kvm.ignore_msrs=1 "
           "kvm.report_ignored_msrs=0 amd_iommu=force_isolation iommu=pt amd_pstate=active nvidia-drm.modeset=1 "
           "rd.driver.blacklist=nouveau modprobe.blacklist=nouveau,nova_core initcall_blacklist=simpledrm_platform_driver_init "
           "split_lock_detect=off pcie_aspm=off").split()
EXTRA = [
    ["rd.luks.options=discard,timeout=0", "rd.lvm.lv=fedora/root", "resume=UUID=1"],
    ["acpi_osi=!Windows 2020"],                         # one GRUB argument with a space (GRUB double-quotes it)
    ['acpi_osi="!Windows', '2020"'],                     # the same written with escaped quotes in a BLS options line
    ['acpi_osi="!Windows 2020"'],
    ["rd.luks.options=\"discard,tpm2-device=auto\""],
    ["systemd.hostname=Bob's-PC", "rd.shell=0", "quiet"],          # a stray apostrophe: systemd reads to the end as one word
    ["vfio-pci.ids=10de:1b80,10de:10f0", "kvm.ignore_msrs=1", "kvm_intel.nested=1", "kvm_amd.npt=1"],
    ["video=efifb:off", "amdgpu.ppfeaturemask=0xffffffff", "i915.enable_guc=3", "nvidia.NVreg_PreserveVideoMemoryAllocations=1"],
    ["rd.udev.log_level=3", "systemd.show_status=false", "rd.plymouth=0", "plymouth.enable=0", "systemd.gpt_auto=0"],
    ["console=tty0", "console=ttyS0,115200n8", "rd.break=0x"],     # rd.break counted on both (control: identical)
    ["dyndbg=file drivers/usb/* +p"], ["parport.dyndbg=file drivers/parport/ieee1284_ops.c +mpf"],
    ["rd.systemd.unit=initrd.target", "systemd.unit=graphical.target", "systemd.mask=foo.service"],
    ["mitigations=auto", "pcie_acs_override=downstream,multifunction", "vfio_iommu_type1.allow_unsafe_interrupts=1"],
    ["root=LABEL=a b"], ["rd.luks.name=1=cr", "rd.luks.key=/k.key:UUID=2", "rd.luks.options=tpm2-device=auto,headless=true"],
    ["\tquiet"], ["a\tb"],                               # tabs inside one argument (unquoted by GRUB)
]
lines = [grub_cmdline(BAZZITE + e) for e in EXTRA] + [grub_cmdline(STOCK_ARGV + without("tgos.mode") + e) for e in EXTRA]
lines += [grub_cmdline(STOCK_ARGV + PROTECTED), grub_cmdline(STOCK_ARGV + PROTECTED + ["rd.luks.options=discard"])]
changed = 0
for line in lines:
    a, b = old.k6_findings(old.parse(line)), new.k6_findings(new.parse(line))
    if (a.gating, a.advisory) != (b.gating, b.advisory):
        changed += 1
        print("CHANGED:", ascii(line[-120:]))
        print("   old gating:", a.gating, "\n   new gating:", b.gating)
        print("   old advisory:", a.advisory, "\n   new advisory:", b.advisory)
print(f"{len(lines)} honest lines, {changed} with different K-6 findings")
