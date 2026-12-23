#!/usr/bin/env python3
"""Do real PCs show a sign of a virtual machine? Published data of others, read with the lists and the code of TGOS (E-692, D-355).

    python3 -I evidence/virtual-signs/real-pcs.py FOLDER [TREE]

FOLDER keeps the downloads (about 1.5 GB, from codeload.github.com, each at the commit below). TREE is the TGOS source whose rules are used
(default: this repository). It writes runs/real-pcs.txt's text to the output. Nothing of the data is copied: the text names the machines
that have a sign, and gives the SHA-256 of the sorted list of everything that was counted. It needs no root, reads no TPM, and takes
about 15 minutes.
"""
from __future__ import annotations

import collections
import hashlib
import re
import sys
import tarfile
import tempfile
import urllib.request
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

WORK, TREE = Path(sys.argv[1]), Path(sys.argv[2]) if len(sys.argv) > 2 else Path(__file__).resolve().parents[2]
sys.path.insert(0, str(TREE / "src"))
from tgos.eventlog import tcg  # noqa: E402
from tgos.policy import virtual  # noqa: E402
from tgos.status import virtsigns  # noqa: E402

DATA = {
    "linuxhw/ACPI": "d6d30c6ef6f45506567f25a302c64f009d8f5f4e", "linuxhw/LsPCI": "716d5be960ffcac591ebb3309361bdce17cf6079",
    "linuxhw/DMI": "57b21bc6fdd863380e99c228c22aafcd1509528c",
    "google/go-eventlog": "79ce21cd03605507297c953bb30a94dcdfa264a1", "google/go-tpm-tools": "df0d6752310165fd126de104877a313eb15ee91f",
    "google/go-attestation": "5b31ff46a2a00064a46fe18384bba0f3ecaba060", "canonical/tcglog-parser": "62c1fa25dffb00565d97fa7ec840d2c8cabcee9d",
    "tpm2-software/tpm2-tools": "f12e679aa13406526e314898686748d0910f8b2c", "tpm2-software/tpm2-tss": "625c4ace520620ad115c0697a30ef88ca9ef8fc3",
    "keylime/rust-keylime": "ede8fc9942e3b986292c14df76666fe67f4bb78b", "Foxboron/sbctl": "b00d3327b564e1e66f66ee3c30bc57b5fa92bcda"}
# linuxhw sorts by the maker and the model in the BIOS's tables, which every one of these virtual machines names
VIRTUAL = re.compile(r"^[^/]+/(QEMU|Bochs|Red Hat/KVM|Optimized Hosting/KVM|VMware[^/]*|innotek[^/]*|Oracle/VirtualBox|Xen|Parallels[^/]*|Microsoft/Virtual[^/]*)/", re.I)
# (XENTA is a maker of real PCs)


def files(repo: str):
    """(name, content) of every file in the repository at its commit."""
    at = WORK / (repo.replace("/", "_") + ".tgz")
    if not at.exists():
        part = at.with_suffix(".part")
        urllib.request.urlretrieve(f"https://codeload.github.com/{repo}/tar.gz/{DATA[repo]}", part)
        part.rename(at)
    with tarfile.open(at, "r|gz") as tar:
        for m in tar:
            if m.isfile():
                yield m.name.partition("/")[2], tar.extractfile(m).read()


def report(repo: str, what: str, counted: list[str], hits: dict[str, list[str]], more: list[str] = ()) -> str:
    def machines(names):
        return len({"/".join(n.split("/")[:5]) for n in names})
    real, vms = [n for n in counted if not VIRTUAL.match(n)], [n for n in counted if VIRTUAL.match(n)]
    marked = [n for n in real if n in hits]
    out = [f"{repo} at {DATA[repo][:12]}: {what}",
           f"  SHA-256 of the sorted names of everything counted: {hashlib.sha256(chr(10).join(sorted(counted)).encode()).hexdigest()}",
           f"  real PCs, by the names in their BIOS: {len(real)} dumps of {machines(real)} machines; with a sign: {len(marked)} dumps of {machines(marked)} machines",
           f"  virtual machines, by the names in their BIOS: {len(vms)} dumps of {machines(vms)} machines; with a sign: {len([n for n in vms if n in hits])} dumps"]
    return "\n".join(out + [f"    {n}: {', '.join(sorted(set(hits[n])))}" for n in sorted(hits)] + list(more)) + "\n"


def acpi() -> str:
    """The headers of a machine's tables, given to acpi_tables(). The names of devices are looked for in the tables' code, where a machine has it."""
    heads, code, makers = collections.defaultdict(list), {}, collections.Counter()
    listed = re.compile(r'^\s*\d+\)\s+\S{3,4}\s+0x\w+\s+0x\w+\s+"([^"]*)"\s+"', re.M)          # acpixtract's list: signature, length, revision, maker
    for name, raw in files("linuxhw/ACPI"):
        text, machine, tables = raw.decode("latin-1"), name.removesuffix(".bin"), []
        if name == machine:
            heads[machine] += [bytes(10) + maker.encode("latin-1").ljust(6)[:6] for maker in listed.findall(text)]
            continue
        for line in text.splitlines():                                                              # every table's bytes, as acpidump prints them
            if re.match(r"\S{4} @ 0x", line):
                tables.append(bytearray())
            elif tables and (m := re.match(r"\s*[0-9A-F]+: ((?:[0-9A-F]{2} ?){1,16})", line)):
                tables[-1] += bytes.fromhex(m[1])
        heads[machine] += [bytes(t[:16]) for t in tables]
        if tables:
            code[machine] = b"\0".join(bytes(t) for t in tables).upper()
    counted, hits = sorted(m for m in heads if heads[m]), {}
    for machine in counted:
        with tempfile.TemporaryDirectory() as folder:
            for i, head in enumerate(heads[machine]):
                (Path(folder) / f"T{i}").write_bytes(head)
            found = virtsigns.acpi_tables(Path(folder))
        found += [f"acpi-device:{d}" for d in virtsigns.ACPI_DEVICES if d.encode() in code.get(machine, b"")]
        makers.update({h[10:16].decode("latin-1").strip("\0 ").upper() for h in heads[machine]})
        if found:
            hits[machine] = found
    return report("linuxhw/ACPI", "ACPI tables", counted, hits, [f"  the tables' code, searched for the devices: {len(code)} machines", f"  makers named in the tables: {len(makers)}"])


def pci() -> str:
    counted, hits, seen = [], {}, collections.Counter()
    device = re.compile(r"^[0-9a-f:.]+ .*?\[[0-9a-f]{4}\].*?\[([0-9a-f]{4}):([0-9a-f]{4})\]")
    for name, raw in files("linuxhw/LsPCI"):
        found, any_device = [], False
        for line in raw.decode("utf-8", "replace").splitlines():
            if m := device.match(line):
                any_device, ids = True, (int(m[1], 16), int(m[2], 16))
                if ids in virtsigns.PCI_DEVICES or (ids[0], None) in virtsigns.PCI_DEVICES:
                    found.append(f"{m[1]}:{m[2]}")
                if ids in ((0x8086, 0x29C0), (0x1022, 0x14D8)):
                    seen[ids[0], bool(VIRTUAL.match(name))] += 1
            elif "Subsystem:" in line and "[{:04x}:{:04x}]".format(*virtsigns.PCI_SUBSYSTEM) in line:
                found.append("subsystem 1af4:1100")
        if any_device:
            counted.append(name)
            if found:
                hits[name] = found
    return report("linuxhw/LsPCI", "PCI devices", counted, hits, [f"  the chipset 8086:29c0, which QEMU imitates and which is no sign: {seen[0x8086, False]} dumps of real PCs, {seen[0x8086, True]} of virtual machines",
                                                                      f"  with AMD's root complex 1022:14d8 (desktops with the socket AM5, and some notebooks): {seen[0x1022, False]} dumps of real PCs"])


def dmi() -> str:
    """Not TGOS's own sign but systemd's word `vm-other`: the bit "System is a virtual machine" in the first BIOS entry (systemd, src/basic/virt.c)."""
    counted, hits = [], {}
    for name, raw in files("linuxhw/DMI"):
        entries = [e for e in re.split(r"\n\s*\n", raw.decode("utf-8", "replace")) if re.search(r"DMI type 0,", e)]
        if entries:
            counted.append(name)
            if "System is a virtual machine" in entries[0]:
                date = re.search(r"Release Date: (\S+)", entries[0])
                hits[name] = [f"BIOS of {date[1] if date else 'unknown date'}"]
    return report("linuxhw/DMI", "the BIOS bit that makes systemd say vm-other (or a name, when it knows one)", counted, hits)


def logs() -> str:
    """Every start-up log in the test data of these projects, each content once, with what TGOS's rule says and the names in it by which a reader can judge it."""
    out, once = ["Start-up logs in the test data of other projects (each content once)"], set()
    for repo in list(DATA)[3:]:
        out.append(f"  {repo} at {DATA[repo][:12]}")
        for name, raw in files(repo):
            digest = hashlib.sha256(raw).hexdigest()
            if b"Spec ID Event03" not in raw[:64] or digest in once:
                continue
            once.add(digest)
            try:
                log = tcg.parse(raw)
            except Exception as e:  # noqa: BLE001 - a log made to be refused
                out.append(f"    {name}: not readable ({type(e).__name__})")
                continue
            version = [ascii(e.decoded[:40]) if isinstance(e.decoded, str) else e.data[:16].hex() for e in log.events if e.pcr == 0 and e.type == tcg.EV_S_CRTM_VERSION]
            other = "a CCEL, which a confidential virtual machine has beside a TPM's log and TGOS does not read; " if "/ccel/" in name else ""
            out.append(f"    {name}: {other}{virtual.firmware(log) or 'no sign'}; version {' '.join(version) or 'none'}; H-CRTM {any(e.type == tcg.EV_EFI_HCRTM_EVENT for e in log.events)}")
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    WORK.mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor(4) as pool:
        for part in [pool.submit(f) for f in (acpi, pci, dmi, logs)]:
            print(part.result(), flush=True)
