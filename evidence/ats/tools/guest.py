#!/usr/bin/python3 -I
import ctypes, os, struct, sys
from pathlib import Path
libc = ctypes.CDLL(None, use_errno=True)
for t, d in (("sysfs", "/sys"), ("proc", "/proc"), ("devtmpfs", "/dev")):
    os.makedirs(d, exist_ok=True)
    libc.mount(t.encode(), d.encode(), t.encode(), 0, None)
print("KERNEL", os.uname().release, "|", Path("/proc/cmdline").read_text().strip(), flush=True)
def ext(c, want):
    at = 0x100
    while at and at + 4 <= len(c):
        head = struct.unpack_from("<I", c, at)[0]
        if head & 0xffff == want:
            return at
        at = head >> 20
    return 0
print("IOMMU units:", sorted(os.listdir("/sys/class/iommu")) if os.path.isdir("/sys/class/iommu") else None, flush=True)
for d in sorted(Path("/sys/bus/pci/devices").iterdir()):
    c = (d / "config").read_bytes()
    ats, acs = ext(c, 0x0f), ext(c, 0x0d)
    g = d / "iommu_group/type"
    if ats or acs:
        print("DEVICE", d.name, "%04x:%04x" % struct.unpack_from("<HH", c), "group", g.read_text().strip() if g.exists() else None,
              *(["| ATS control 0x%04x: %s" % (v := struct.unpack_from("<H", c, ats + 6)[0], "ON" if v & 0x8000 else "off")] if ats else []),
              *(["| ACS can 0x%04x, control 0x%04x: blocking of translated requests %s" % (*(w := struct.unpack_from("<HH", c, acs + 4)), "ON" if w[1] & 2 else "off")] if acs else []), flush=True)
k = os.open("/dev/kmsg", os.O_RDONLY | os.O_NONBLOCK)
while True:
    try:
        line = os.read(k, 8192).decode(errors="replace").split("\n")[0]
    except (BlockingIOError, BrokenPipeError):
        break
    if any(w in line for w in ("AMD-Vi", "iommu:", "Configured ACS", "DMAR")):
        print("LOG", line.split(";", 1)[1], flush=True)
print("END", flush=True)
os.sync()
libc.reboot(0x4321fedc)
