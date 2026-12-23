import importlib.util, subprocess, sys, tempfile
from pathlib import Path
REPO, BASE = Path("/tmp/rv312"), Path("/tmp/base-read")
spec = importlib.util.spec_from_file_location("small_kernel_vm", REPO / "lab/small-kernel-vm.py")
vm = importlib.util.module_from_spec(spec); spec.loader.exec_module(vm)
vm.INIT = Path("/tmp/ku/ats/guest.py").read_text()
w = Path(tempfile.mkdtemp(prefix="ats.")); vm.initrd(BASE, w / "initrd")
protected = "intel_iommu=on amd_iommu=force_isolation iommu.passthrough=0 iommu.strict=1 efi=disable_early_pci_dma"
AMD, INTEL = ["-device", "amd-iommu,device-iotlb=on"], ["-device", "intel-iommu,device-iotlb=on"]
for name, iommu, line in (("AMD, no parameters (General mode)", AMD, ""), ("AMD, the protected line", AMD, protected), ("AMD, the protected line without force_isolation", AMD, protected.replace("amd_iommu=force_isolation ", "")),
                          ("AMD, no parameters but pci=noats", AMD, "pci=noats"), ("AMD, the protected line and pci=noats", AMD, protected + " pci=noats"),
                          ("Intel, the protected line", INTEL, protected), ("Intel, the protected line and pci=noats", INTEL, protected + " pci=noats")):
    print("=====", name, flush=True)
    r = subprocess.run(["qemu-system-x86_64", "-M", "q35,kernel-irqchip=split", "-accel", "kvm", "-accel", "tcg", "-cpu", "max", "-m", "1500", "-nographic", "-no-reboot", "-nodefaults", "-serial", "stdio", *iommu,
        "-device", "pcie-root-port,id=rp1,chassis=1,slot=1", "-device", "virtio-net-pci,bus=rp1,ats=on,iommu_platform=on,disable-legacy=on",
        "-kernel", str(next((BASE / "usr/lib/modules").glob("*/vmlinuz"))), "-initrd", str(w / "initrd"), "-append", "console=ttyS0 quiet loglevel=4 panic=-1 " + line],
        stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace", timeout=400)
    print("\n".join(l.strip() for l in (r.stdout + r.stderr).splitlines() if l.strip()), flush=True)
