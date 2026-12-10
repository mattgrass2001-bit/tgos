#!/usr/bin/env python3
"""Does a TGOS image have a driver, and the driver's firmware, for every device of a PC?

    python3 hw-support.py DEVICES.json [--root DIR]     a device list exported on Windows (tools/windows-devices.ps1)
    python3 hw-support.py --this-system [--root DIR]    the devices of the running PC (/sys), for a check on TGOS itself

Run it inside the image (podman run --rm -v DIR:/hw:ro IMAGE python3 /hw/hw-support.py /hw/devices.json) or on an installed
TGOS. It reads only files: the kernel's module aliases (modules.alias, modules.builtin.modinfo), the blacklists in modprobe.d,
the firmware each matching driver declares (modinfo), the firmware files in /usr/lib/firmware, and for the graphics the Mesa
drivers. It loads nothing.

"Essential" devices are the ones a gaming PC cannot do without (graphics, network, audio, disks, USB, Bluetooth, TPM). A match is
a module alias that matches the device's modalias, the rule by which udev loads drivers; a blacklisted module is shown but does
not count. The "driver" lines are such matches, not proof that the driver takes the device, and the kernel build keeps only the
first built-in driver of an alias (tpm_tis for the TPM, although tpm_crb drives firmware TPMs such as Intel PTT; the TPM line
therefore also requires CONFIG_TCG_CRB). With --this-system an essential device must also have a driver bound to it (sysfs), so
there the result says whether the drivers actually took the devices. Firmware is checked only for the chips of the PC the
patterns below were written for (CHIP_FIRMWARE), because a driver declares the files of every chip it supports.
Exit status: 0 when every essential device is covered, 1 otherwise.
"""
import argparse
import fnmatch
import glob
import json
import os
import re
import subprocess
import sys

# Firmware a driver needs for the chips of the project lead's PC (declared names are filtered with these patterns). AMD Radeon
# RX 9070 XT (Navi 48): GC 12.0.1, PSP and SMU 14.0.3, DCN 4.0.1, SDMA 7.0.1, VCN 5.0.0. Intel Arrow Lake graphics: the Meteor
# Lake family's GuC, HuC, GSC and DMC files (mtl_*), plus arl_* where the driver declares them. Realtek RTL8922AE (Wi-Fi 7 and
# its Bluetooth) and RTL8125 (2.5 GbE). Every pattern must match at least one declared file, or the pattern itself is wrong.
CHIP_FIRMWARE = {
    "amdgpu": r"^amdgpu/(gc_12_0_1|psp_14_0_3|smu_14_0_3|dcn_4_0_1|sdma_7_0_1|vcn_5_0_0)[_.]",
    "i915": r"^i915/(mtl|arl)_",
    "xe": r"^(i915|xe)/(mtl|arl)_",
    "rtw89_8922a": r"^rtw89/rtw8922a",  # rtw89_8922ae (the PCI part) depends on it and declares no firmware itself
    "btrtl": r"^rtl_bt/rtl8922a",        # btusb depends on it
    "r8169": r"^rtl_nic/rtl8125",
    "intel_vpu": r"^intel/vpu/vpu_(37|40)xx",
}
ESSENTIAL_CLASSES = ("03", "02", "0403", "0106", "0108", "0c03")  # display, network, HD audio, SATA, NVMe, USB


def kernel_dir(root):
    dirs = sorted(d for d in glob.glob(os.path.join(root, "usr/lib/modules/*")) if os.path.isfile(os.path.join(d, "modules.alias")))
    if len(dirs) != 1:
        sys.exit(f"expected one kernel in {root}usr/lib/modules, found {[os.path.basename(d) for d in dirs]}")
    return dirs[0]


def load_aliases(kdir):
    aliases = []
    with open(os.path.join(kdir, "modules.alias"), encoding="utf-8") as f:
        for line in f:
            parts = line.split()
            if len(parts) == 3 and parts[0] == "alias":
                aliases.append((parts[1], parts[2], False))
    builtin_fw = {}
    path = os.path.join(kdir, "modules.builtin.modinfo")
    if os.path.exists(path):
        with open(path, "rb") as f:
            for entry in f.read().split(b"\0"):
                m = re.match(rb"^([A-Za-z0-9_]+)\.(alias|firmware)=(.+)$", entry)
                if not m:
                    continue
                mod, key, val = m.group(1).decode(), m.group(2).decode(), m.group(3).decode()
                if key == "alias":
                    aliases.append((val, mod, True))
                else:
                    builtin_fw.setdefault(mod, []).append(val)
    return aliases, builtin_fw


def blacklisted(root):
    """Modules that modprobe.d keeps from being loaded by alias ('blacklist NAME')."""
    names = set()
    for pattern in ("usr/lib/modprobe.d/*.conf", "etc/modprobe.d/*.conf", "run/modprobe.d/*.conf"):
        for path in glob.glob(os.path.join(root, pattern)):
            with open(path, errors="replace") as f:
                for line in f:
                    words = line.split("#", 1)[0].split()
                    if len(words) == 2 and words[0] == "blacklist":
                        names.add(words[1].replace("-", "_"))
    return names


def modinfo(kver, root, module, field):
    cmd = ["modinfo", "-k", kver, "-F", field, module]
    if root != "/":
        cmd[1:1] = ["-b", root]
    r = subprocess.run(cmd, capture_output=True, text=True)
    return [x for x in r.stdout.replace(",", "\n").split("\n") if x.strip()] if r.returncode == 0 else None


def firmware_present(root, name):
    base = os.path.join(root, "usr/lib/firmware", name)
    return any(os.path.exists(base + ext) for ext in ("", ".xz", ".zst"))


def modalias_of(dev):
    if dev.get("modalias"):
        return dev["modalias"]
    bus = dev.get("bus")
    if bus == "pci":
        c = (dev.get("class") or "000000").upper()
        return "pci:v0000{vendor}d0000{device}sv0000{subvendor}sd0000{subdevice}bc{0}sc{1}i{2}".format(c[0:2], c[2:4], c[4:6], **{k: dev[k].upper() for k in ("vendor", "device", "subvendor", "subdevice")})
    if bus == "usb":
        c = (dev.get("class") or "000000").upper()
        return f"usb:v{dev['vendor'].upper()}p{dev['device'].upper()}d0000dc{c[0:2]}dsc{c[2:4]}dp{c[4:6]}ic{c[0:2]}isc{c[2:4]}ip{c[4:6]}in00"
    if bus == "acpi":
        return f"acpi:{dev['hid']}:"
    return ""


def bound(path):
    link = os.path.join(path, "driver")
    return os.path.basename(os.readlink(link)) if os.path.islink(link) else ""


def this_system(sysfs="/sys"):
    devs = []
    for d in sorted(glob.glob(os.path.join(sysfs, "bus/pci/devices/*"))):
        ma = open(os.path.join(d, "modalias")).read().strip()
        m = re.search(r"bc([0-9A-F]{2})sc([0-9A-F]{2})i([0-9A-F]{2})$", ma)
        devs.append({"bus": "pci", "modalias": ma, "class": "".join(m.groups()) if m else "", "name": os.path.basename(d), "in_use": bound(d)})
    for d in sorted(glob.glob(os.path.join(sysfs, "bus/usb/devices/*:*"))):
        ma = open(os.path.join(d, "modalias")).read().strip()
        if re.search(r"icE0isc01ip01", ma):  # Bluetooth interfaces only
            devs.append({"bus": "usb", "modalias": ma, "class": "E00101", "name": os.path.basename(d), "in_use": bound(d)})
    tpm = os.path.join(sysfs, "class/tpm/tpm0/device")  # the TPM through its own class: tpm_crb binds as a platform driver
    if os.path.exists(tpm):
        p = os.path.join(tpm, "modalias")
        ma = open(p).read().strip() if os.path.exists(p) else "acpi:MSFT0101:"
        devs.append({"bus": "acpi", "modalias": ma, "name": "TPM 2.0 (tpm0)", "in_use": bound(tpm)})
    else:
        devs.append({"bus": "acpi", "modalias": "acpi:MSFT0101:", "name": "TPM 2.0 (no /sys/class/tpm/tpm0)", "in_use": ""})
    return devs


def essential(dev):
    if dev.get("bus") in ("usb", "acpi"):
        return True
    c = (dev.get("class") or "").lower()
    return any(c.startswith(p) for p in ESSENTIAL_CLASSES)


def mesa(root):
    out = []
    r = subprocess.run(["rpm", "--root", root, "-q", "--qf", "%{NAME}-%{VERSION}-%{RELEASE}.%{ARCH}\\n",
                        "mesa-vulkan-drivers", "mesa-dri-drivers", "kernel"], capture_output=True, text=True)
    out += [("package", l.strip()) for l in r.stdout.splitlines() if l.strip()]
    for label, pattern in (("RADV, 64-bit (Vulkan, AMD)", "usr/lib64/libvulkan_radeon.so"), ("RADV, 32-bit (Vulkan, AMD; older games)", "usr/lib/libvulkan_radeon.so"),
                           ("radeonsi (OpenGL, AMD)", "usr/lib64/libgallium-*.so"), ("ANV, 64-bit (Vulkan, Intel)", "usr/lib64/libvulkan_intel.so")):
        files = glob.glob(os.path.join(root, pattern))
        if not files:
            out.append((label, "MISSING"))
            continue
        data = open(files[0], "rb").read()
        knows = b"gfx1201" in data if "AMD" in label else True
        out.append((label, f"{os.path.relpath(files[0], root)}" + ("" if "Intel" in label else f", knows gfx1201 (RX 9070 XT): {'yes' if knows else 'NO'}")))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("devices", nargs="?", help="device list (JSON) from tools/windows-devices.ps1")
    ap.add_argument("--this-system", action="store_true", help="check the devices of the running PC")
    ap.add_argument("--root", default="/", help="the image's root (default /)")
    ap.add_argument("--sysfs", default="/sys", help=argparse.SUPPRESS)  # for tests
    a = ap.parse_args()
    if bool(a.devices) == a.this_system:
        ap.error("give a device list or --this-system")
    root = a.root if a.root.endswith("/") else a.root + "/"
    kdir = kernel_dir(root); kver = os.path.basename(kdir)
    aliases, builtin_fw = load_aliases(kdir)
    blocked = blacklisted(root)
    devs = this_system(a.sysfs) if a.this_system else json.load(open(a.devices, encoding="utf-8-sig"))
    print(f"kernel {kver}; {len(aliases)} module aliases; {len(blocked)} modules blacklisted; {len(devs)} devices"
          + ("; this PC's own devices (sysfs)" if a.this_system else ""))
    problems, fw_cache, unused_patterns = [], {}, set(CHIP_FIRMWARE)

    def firmware_of(module, builtin):
        if module in fw_cache:
            return fw_cache[module]
        mods, fw, todo, seen = [], [], [module], set()
        while todo:  # the module and the modules it depends on (rtw89_8922ae -> rtw89_8922a, btusb -> btrtl)
            m = todo.pop()
            if m in seen:
                continue
            seen.add(m); mods.append(m)
            if m in builtin_fw or (builtin and m == module):
                declared = builtin_fw.get(m, [])
            else:
                declared = modinfo(kver, root, m, "firmware") or []
                todo += [d.replace("-", "_") for d in (modinfo(kver, root, m, "depends") or [])]
            pat = CHIP_FIRMWARE.get(m)
            if pat:
                chosen = [f for f in declared if re.search(pat, f)]
                if chosen:
                    unused_patterns.discard(m)
                fw += [(m, f, firmware_present(root, f)) for f in chosen]
        fw_cache[module] = (mods, fw)
        return fw_cache[module]

    for dev in devs:
        ma = modalias_of(dev)
        matches = sorted({(mod, bi) for pat, mod, bi in aliases if fnmatch.fnmatchcase(ma, pat)})
        usable = [(m, bi) for m, bi in matches if m not in blocked]
        ess = essential(dev)
        name = dev.get("name", "")
        print(f"\n{'ESSENTIAL' if ess else 'other    '} {ma}\n    {name}" + (f" (driver bound on this PC: {dev['in_use'] or 'none'})" if "in_use" in dev else ""))
        if ess and "in_use" in dev and not dev["in_use"]:
            problems.append(f"{name}: no driver bound to it on this PC")
        if not matches:
            print("    driver (alias match): none" + (" -> PROBLEM" if ess else " (nothing to drive, or handled by the PCI core)"))
            if ess:
                problems.append(f"{name}: no driver")
            continue
        print("    driver (alias match): " + ", ".join(f"{m}{' (built in)' if bi else ''}{' (blacklisted)' if m in blocked else ''}" for m, bi in matches))
        if ess and not usable:
            problems.append(f"{name}: only blacklisted drivers")
        if ma.startswith("acpi:MSFT0101"):  # TPM 2.0: firmware TPMs such as Intel PTT use the CRB interface (tpm_crb), others TIS
            cfg = os.path.join(kdir, "config")
            if os.path.exists(cfg):
                lines = [l.strip() for l in open(cfg) if re.match(r"^CONFIG_TCG_(CRB|TIS|TPM)=", l)]
                print("    kernel: " + ", ".join(lines))
                if not any(re.match(r"^CONFIG_TCG_CRB=[ym]$", l) for l in lines):
                    problems.append(f"{name}: the kernel has no tpm_crb (CONFIG_TCG_CRB), which firmware TPMs such as Intel PTT need")
        for mod, bi in usable:
            mods, fw = firmware_of(mod, bi)
            for m, f, ok in fw:
                print(f"    firmware ({m}): {f}: {'present' if ok else 'MISSING'}")
                if not ok and ess:
                    problems.append(f"{name}: firmware {f} missing")

    print("\n--- graphics userspace")
    for k, v in mesa(root):
        print(f"    {k}: {v}")
        if "MISSING" in v or v.endswith("NO"):
            problems.append(f"graphics: {k}: {v}")
    used = {m for m in CHIP_FIRMWARE if m in fw_cache or any(m in fw_cache[k][0] for k in fw_cache)}
    for m in sorted(used & unused_patterns):
        problems.append(f"the firmware pattern for {m} matched no declared file: check CHIP_FIRMWARE")
    print()
    if problems:
        print("RESULT: PROBLEMS\n" + "\n".join("  - " + p for p in problems))
        return 1
    print("RESULT: every essential device has a driver" + (" bound to it" if a.this_system else "")
          + ", and the firmware this PC's chips need is present")
    return 0


if __name__ == "__main__":
    sys.exit(main())
