#!/usr/bin/env python3
"""Write the firmware's start entries into an OVMF variable store.
usage: vars.py IN OUT ORDER [--db CERT]   ORDER: tgos-first | windows-first | tgos-only | windows-only | none"""
import subprocess
import sys

from virt.firmware.efi import bootentry, devpath, ucs16
from virt.firmware.varstore import edk2

src, out, order = sys.argv[1:4]
cert = sys.argv[sys.argv.index("--db") + 1] if "--db" in sys.argv else None
if cert:
    # the stand-in's key into db, next to Microsoft's keys (as Microsoft's Windows key is on a real PC)
    tool = sys.argv[0].rsplit("/", 1)[0] if "/" in sys.argv[0] else "."
    subprocess.run([f"{tool}/venv/bin/virt-fw-vars", "-i", src, "-o", out, "--add-db",
                    "bbbbbbbb-0000-4000-8000-000000000000", cert], check=True, capture_output=True)
    src = out

store = edk2.Edk2VarStore(src)
varlist = store.get_varlist()


def path(filename):
    hd = devpath.DevicePathElem()
    hd.set_gpt(1, 2048, 409600, "aaaaaaaa-0000-4000-8000-000000000001")   # the EFI partition of build.sh
    fp = devpath.DevicePathElem()
    fp.set_filepath(filename)
    p = devpath.DevicePath()
    p.append(hd)
    p.append(fp)
    return p


entries = {"tgos-first": [0, 1], "windows-first": [1, 0], "tgos-only": [0], "windows-only": [1], "none": []}[order]
if 0 in entries:
    varlist.set_boot_entry(0, "Bazzite", path("\\EFI\\fedora\\shimx64.efi"))
if 1 in entries:
    varlist.set_boot_entry(1, "Windows Boot Manager", path("\\EFI\\Microsoft\\Boot\\bootmgfw.efi"))
if entries:
    var = varlist.get("BootOrder") or varlist.create("BootOrder")
    var.set_boot_order(entries)
store.write_varstore(out, varlist)
