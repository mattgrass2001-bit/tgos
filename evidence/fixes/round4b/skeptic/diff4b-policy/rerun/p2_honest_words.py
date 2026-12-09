#!/usr/bin/env python3
"""False-fail probe: honest and hardening kernel words on the protected line and on a line without the marker (K-6, IO-1, verdict).
Sources of the words: Bazzite/TGOS image scripts (evidence/fixes/round4b/verdict/image_kargs.txt), NVIDIA/RPM Fusion and VFIO guides,
the KSPP recommended settings and Kicksecure security-misc (hardening), Documentation/admin-guide/kernel-parameters.txt."""
import sys
import h
HARDWARE = """quiet rhgb splash console=tty0 console=ttyS0,115200n8 loglevel=3 rd.udev.log_level=3 rootflags=subvol=root,compress=zstd:1
 bluetooth.disable_ertm=1 preempt=full nvidia-drm.modeset=1 nvidia-drm.fbdev=1 nvidia.NVreg_PreserveVideoMemoryAllocations=1
 rd.driver.blacklist=nouveau,nova_core modprobe.blacklist=nouveau,nova_core initcall_blacklist=simpledrm_platform_driver_init
 initcall_blacklist=acpi_cpufreq_init initcall_blacklist=sysfb_init initcall_blacklist=algif_aead_init plymouth.use-simpledrm=0
 acpi=strict amd_pstate=active amd_pstate=guided intel_pstate=active amdgpu.dcdebugmask=0x410 amdgpu.dcfeaturemask=0x402
 amdgpu.ppfeaturemask=0xffffffff amdgpu.sg_display=0 i915.enable_dc=0 kvm.ignore_msrs=1 kvm.report_ignored_msrs=0 pcie_aspm=off
 pcie_aspm.policy=performance pcie_port_pm=off nowatchdog nmi_watchdog=0 tsc=directsync tsc=reliable clocksource=tsc
 split_lock_detect=off video=eDP-1:panel_orientation=left_side_up fbcon=rotate:1 drm.edid_firmware=eDP-1:edid/x.bin
 hid_apple.fnmode=2 module_blacklist=hid_sensor_hub pci=nommconf pci=noaer pci=realloc pstore.backend=ramoops
 reserve_mem=64K:4096:ramoops zswap.enabled=1 transparent_hugepage=madvise threadirqs mem_sleep_default=deep
 nvme_core.default_ps_max_latency_us=0 usbcore.autosuspend=-1 rd.luks.options=discard resume=UUID=1-2 net.ifnames=0
 no_timer_check amd_iommu=on acpi_osi=Linux acpi_backlight=native snd_hda_intel.power_save=0 systemd.show_status=0
 systemd.gpt_auto=0 zram.num_devices=1 tsx=on processor.max_cstate=1 intel_idle.max_cstate=1 efi=runtime""".split()
HARDENING = """hardened_usercopy=1 init_on_alloc=1 init_on_free=1 randomize_kstack_offset=on page_alloc.shuffle=1 slab_nomerge pti=on
 mitigations=auto mitigations=auto,nosmt nosmt nosmt=force spectre_v2=on spectre_v2_user=on spectre_bhi=on
 spec_store_bypass_disable=on l1tf=full,force mds=full,nosmt tsx=off tsx_async_abort=full,nosmt mmio_stale_data=full,nosmt
 retbleed=auto,nosmt gather_data_sampling=force spec_rstack_overflow=safe-ret spec_rstack_overflow=ibpb
 reg_file_data_sampling=on indirect_target_selection=on indirect_target_selection=force tsa=on vmscape=force l1d_flush=on
 kvm.nx_huge_pages=force kvm.nx_huge_pages=auto kvm.nx_huge_pages=on kvm-intel.vmentry_l1d_flush=always
 kvm-intel.vmentry_l1d_flush=cond kvm.mitigate_smt_rsb=1 hash_pointers=always vsyscall=none vdso32=0 debugfs=off debugfs=no-mount
 proc_mem.force_override=never proc_mem.force_override=ptrace ia32_emulation=0 kfence.sample_interval=100 random.trust_cpu=off
 random.trust_bootloader=off oops=panic ibt=on sysctl.kernel.randomize_va_space=2 intremap=on intremap=no_x2apic_optout
 microcode=force_minrev ima_hash=sha512 rodata=on selinux=1 enforcing=1 slab_debug=FZ""".split()
bad = 0
for title, words in (("hardware, distribution and gaming words", HARDWARE), ("hardening words", HARDENING)):
    print(f"== {title}: {len(words)} words, each alone on the genuine line, REAL Verifier (VIRTUAL TPM)")
    for w in words:
        for remove in ((), (h.MARK,)):
            res = h.remote(remove, [w])
            v, c = h.verdict(res), h.S.by_id(res)
            if v["state"] != "met_on_virtual_tpm":
                bad += 1
                print(f"  FALSE FAIL  {w}  ({'general' if remove else 'protected'} line): {v['state']} failing={v['failing']}")
                print(f"     K-6: {c['K-6']['detail'][:230]}")
                print(f"     remediation: {c['K-6']['remediation'][:150]}")
print("words that fail:", bad)
