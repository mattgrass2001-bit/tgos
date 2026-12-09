#!/usr/bin/env python3
"""Final review: extra words on the genuine measured line -> the real verdict (remote mode, attester claims a perfect machine).
PYTHONPATH=src:tests python3 words.py"""
import sys
from pathlib import Path
R = Path(__file__).resolve().parents[4]; sys.path[:0] = [str(R / "src"), str(R / "tests")]
import test_cmdline_semantics as cs
P, G = cs.STOCK_ARGV + cs.PROTECTED, cs.STOCK_ARGV + cs.without("tgos.mode")
HOSTILE = """video=macbook video=efifb:stride:65536,height:16384 disableapic disableapic=1 nolapic nolapic=0 video=efifb:macbook video=efifb:imac7 video=efifb:nowc,mini31 video=efifb:base:0x40000000
video=efifb:,base:0x1 video=efifb:nowc,width:1,base:1 video=vesafb:base:1 earlyprintk=pciserial,force,0:3.0 earlyprintk=pciserial,0:3.0 earlyprintk=serial,0xcf8
trace_instance=x@0x1:1M trace-instance=x@0x1:1M trace_instance=x@@1:1M trace_instance=x@+1:1M earlycon=uart8250,0x1000 earlycon=uart,mmio,0x1 console=uart,mmio32be,0x1 console=uart8250,0X1000
ramoops.mem_address=0x1000 pstore.backend=ramoops pcie_acs_override=downstream,multifunction pci=disable_acs_redir=pci:0:0 pci=noats elfcorehdr=1 pci=conf2 pci=off
reserve_mem=1M:4096:a iommu.forcedac=1 crashkernel=256M initrdmem=0x1000,4096 noexec=off vsyscall=emulate""".split()
HONEST = """video=HDMI-A-1:1920x1080@60 video=DP-1:2560x1440@144e video=eDP-1:d video=DP-2:3840x2160MR-32@120 video=DP-3:panel_orientation=right_side_up video=efifb:off
video=efifb:nobgrt video=simplefb:off video=vesafb:off video=vesafb:off,efifb:off video=1920x1080 video=HDMI-A-1:e video=VGA-1:1024x768M@60m console=tty0 console=ttyS0,115200n8 console=ttyS0,115200 console=tty1
console=hvc0 console=uart8250,io,0x3f8,115200n8 earlycon earlycon=efifb earlycon=efifb,ram earlycon=uart8250,io,0x3f8 earlyprintk=vga,keep earlyprintk=efi,keep earlyprintk=ttyS0,115200 earlyprintk=xdbc,keep earlyprintk=dbgp
nvidia-drm.modeset=1 nvidia-drm.fbdev=1 nvidia.NVreg_PreserveVideoMemoryAllocations=1 nvidia.NVreg_EnableGpuFirmware=0 rd.driver.blacklist=nouveau modprobe.blacklist=nouveau rd.driver.blacklist=nouveau,nova_core initcall_blacklist=simpledrm_platform_driver_init
amdgpu.ppfeaturemask=0xffffffff amdgpu.dcdebugmask=0x10 amdgpu.sg_display=0 amdgpu.gttsize=8128 ttm.pages_limit=2097152 radeon.si_support=0 amdgpu.si_support=1 radeon.cik_support=0 amdgpu.cik_support=1 i915.enable_psr=0 i915.enable_guc=3 xe.force_probe=* i915.force_probe=!56a0
amd_pstate=active amd_pstate=guided intel_pstate=passive split_lock_detect=off preempt=full threadirqs bluetooth.disable_ertm=1 usbhid.mousepoll=1 mitigations=auto nowatchdog nmi_watchdog=0 tsc=reliable clocksource=tsc
pci=noaer pci=realloc pcie_aspm=off pcie_aspm.policy=performance pcie_port_pm=off nvme_core.default_ps_max_latency_us=0 processor.max_cstate=5 intel_idle.max_cstate=1 idle=nomwait rcu_nocbs=0-15 acpi_enforce_resources=lax acpi_osi=Linux acpi_osi=!Linux
fbcon=map:0 fbcon=rotate:1 gpiolib_acpi.ignore_interrupt=AMDI0030:00@8 i2c_hid.polling_mode=1 plymouth.force-scale=1 vt.global_cursor_default=0 zswap.enabled=0 kvm.ignore_msrs=1 kvm.report_ignored_msrs=0 transparent_hugepage=always nolapic_timer lapic drm.edid_firmware=DP-1:edid/x.bin
iommu=pt amd_iommu=on rd.luks.uuid=luks-1 rhgb quiet splash loglevel=3 bazzite.x=1 amdgpu.gpu_recovery=1 snd_hda_intel.power_save=0 libata.force=noncq hid_apple.fnmode=2 resume=UUID=1 systemd.zram=0""".split()
for title, words in (("HOSTILE / QUESTIONABLE", HOSTILE), ("HONEST", HONEST)):
    print("==", title)
    for w in words:
        a, b = cs.appraise(P + [w])[2], cs.appraise(G + [w])[2]
        if title == "HONEST" and a["state"] == b["state"] == "met": continue
        print(f"  {w:48s} protected: {a['state']:8s}{','.join(a['failing']):10s} general: {b['state']:8s}{','.join(b['failing'])}")
    print("  (rows not shown are met on both lines)" if title == "HONEST" else "")
