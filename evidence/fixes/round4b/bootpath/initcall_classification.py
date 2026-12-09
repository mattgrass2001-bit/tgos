"""DV-R02 support: every initcall of the TGOS kernel, how measured.ima_seal_params() classifies it (this tree and the
pre-round-4b snapshot), and the proof of each security-relevant name against the Linux v7.3.5 source.

Inputs (lab-local, read-only):
  SYSMAP  /usr/lib/modules/7.3.5-ogc3.1.fc45.x86_64/System.map of localhost/tgos:dev2, byte-identical in
          localhost/tgos-nvidia:dev (SHA-256 below; `podman run --rm --pull=never --network=none ... cat`)
  SRC     upstream v7.3.5 files with provenance in fetch_sources.log and fetch_sources_2.log
The kernel's initcall entries are the System.map symbols __initcall__kmod_<object>__<counter>_<line>_<function><level>
(include/linux/init.h ____define_initcall): <line> is the source line of the registration, so "same function, same line" in
the v7.3.5 file of that object proves which code it is.

  python3 -B initcall_classification.py              # the report (initcall_classification.txt)
  python3 -B initcall_classification.py --fixture F  # write the compact list that tests/test_bootpath_r4b.py reads
"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

REPO = Path("/srv/tgos-lab/repo")
SNAP = Path("/srv/tgos-lab/snap/pre-r4b-20261204")
SYSMAP = Path("/srv/tgos-lab/r4b-bootpath/kernel/System.map.localhost_tgos_dev2")
SYSMAP_SHA256 = "8cddfc651c51aac073b6723945f4580f4a6f4030eccba4a2591be185feda3bd7"
SRC = Path("/srv/tgos-lab/r4b-bootpath/src")
SRC_R4 = Path("/srv/tgos-lab/r4-bootpath-b/src")        # round 4's copies (evidence/fixes/round4/bootpath/r4b/fetch_sources.log)
KERNEL = "7.3.5-ogc3.1.fc45.x86_64"
LEVELS = {"early": "early_initcall", "0": "pure_initcall", "1": "core_initcall", "1s": "core_initcall_sync",
          "2": "postcore_initcall", "3": "arch_initcall", "4": "subsys_initcall", "4s": "subsys_initcall_sync",
          "5": "fs_initcall", "5s": "fs_initcall_sync", "rootfs": "rootfs_initcall", "6": "device_initcall",
          "6s": "device_initcall_sync", "7": "late_initcall", "7s": "late_initcall_sync",
          "con": "console_initcall (console_init() calls it directly: initcall_blacklist does not apply)"}
ENTRY = re.compile(r"__initcall__kmod_(?P<obj>.+?)__(?P<n>\d+)_(?P<line>\d+)_(?P<rest>.+)$")

# Source directories whose initcalls EAC-1/5/6/7/8 and the IMA seal depend on, by the object names they are built as. Every
# initcall of these objects must be classified (checked below); an object name alone can be ambiguous (arch/x86/events/amd/
# iommu.c is also "iommu"), which only makes the check broader.
RELEVANT_OBJECTS = {
    "drivers/iommu, arch/x86/kernel/pci-dma.c (EAC-5)": {"iommu", "iommu_sysfs", "dma_iommu", "irq_remapping", "dmar",
                                                         "virtio_iommu", "pci_dma"},
    "security/lsm_init.c (EAC-6, LSMs), security/integrity": {"lsm_init", "integrity"},
    "kernel/kexec_core.c (EAC-7)": {"kexec_core"},
    "certs, crypto/asymmetric_keys (EAC-1)": {"system_keyring", "blacklist", "asymmetric_keys", "x509_key_parser"},
    "drivers/char/tpm (seal)": {"tpm", "tpm_tis", "tpm_crb"},
}

CLASSIFY = r'''
import json, sys
from tgos.policy import cmdline as kcmd, measured
out = {}
for fn in json.load(sys.stdin):
    sp = measured.ima_seal_params(kcmd.parse("/vmlinuz initcall_blacklist=" + fn))   # not a protected line
    sec = getattr(sp, "security_initcalls", None)
    out[fn] = ("disables" if sp.disables else "harmless" if sp.ignored else
               "security" if (sec if sec is not None else [p for p in sp.protected_only if "security-relevant" in p])
               else "unknown")
print(json.dumps(out))
'''


def initcalls() -> list[tuple[str, str, int, str]]:
    """(level, object, source line, function) in link order."""
    data = SYSMAP.read_bytes()
    assert hashlib.sha256(data).hexdigest() == SYSMAP_SHA256, "System.map differs from the images'"
    out = []
    for line in data.decode().splitlines():
        m = ENTRY.match(line.split()[2])
        if m:
            lvl = max((lv for lv in LEVELS if m["rest"].endswith(lv)), key=len)
            out.append((lvl, m["obj"], int(m["line"]), m["rest"][:-len(lvl)]))
    return out


def aliases(names: set[str]) -> dict[str, list[str]]:
    """Other symbols at the same address: initcall_blacklisted() compares the name kallsyms finds for the address, which is
    the first of them (kernel/kallsyms.c get_symbol_pos), so an alias could be the name that blocks the function."""
    by_addr = defaultdict(list)
    for line in SYSMAP.read_text().splitlines():
        addr, _, name = line.split()[:3]
        by_addr[addr].append(name)
    return {n: [x for x in group if x != n] for group in by_addr.values() for n in group if n in names and len(group) > 1}


def classify(tree: Path, names: list[str]) -> dict[str, str]:
    r = subprocess.run([sys.executable, "-B", "-c", CLASSIFY], input=json.dumps(names), capture_output=True, text=True,
                       env={"PYTHONPATH": str(tree / "src"), "PATH": "/usr/bin:/bin"}, check=True)
    return json.loads(r.stdout)


def source_sites() -> dict[str, list[tuple[str, int, str]]]:
    """function -> [(file, line, macro)] of every initcall registration in the fetched v7.3.5 sources. module_*_driver(X) and
    builtin_*_driver(X) define X_init (include/linux/device/driver.h)."""
    rx = re.compile(r"^[ \t]*((?:\w+_)?initcall(?:_sync)?|module_init|(?:module|builtin)_\w*driver)\((\w+)(?:,[^)]*)?\);", re.M)
    out = defaultdict(list)
    for f in sorted([*SRC.glob("linux-v7.3.5_*"), *(g for g in SRC_R4.glob("linux-v7.3.5_*") if not (SRC / g.name).exists())]):
        text = f.read_text(errors="replace")
        for m in rx.finditer(text):
            fn = f"{m[2]}_init" if m[1].endswith("driver") else m[2]
            out[fn].append((f.name.removeprefix("linux-v7.3.5_"), text.count("\n", 0, m.start()) + 1, m[1]))
    return out


def fixture(path: Path) -> None:
    rows = sorted(set(initcalls()))
    head = (f"# Initcalls of the TGOS kernel {KERNEL}: level, object, source line, function (System.map symbols\n"
            f"# __initcall__kmod_<object>__<n>_<line>_<function><level>; System.map SHA-256 {SYSMAP_SHA256},\n"
            "# identical in localhost/tgos:dev2 and localhost/tgos-nvidia:dev 0.1.1). Generated by\n"
            "# evidence/fixes/round4b/bootpath/initcall_classification.py --fixture\n")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(head + "".join(f"{lv}\t{obj}\t{line}\t{fn}\n" for lv, obj, line, fn in rows), newline="\n")
    print(f"{path}: {len(rows)} rows, {path.stat().st_size} bytes")


def main() -> None:
    if sys.argv[1:2] == ["--fixture"]:
        return fixture(Path(sys.argv[2]))
    sys.path.insert(0, str(REPO / "src"))
    from tgos.policy import measured

    calls = initcalls()
    names = sorted({c[3] for c in calls})
    now, pre = classify(REPO, names), classify(SNAP, names)
    by_name = defaultdict(list)
    for c in calls:
        by_name[c[3]].append(c)
    sites = source_sites()
    print(f"TGOS kernel {KERNEL}, System.map SHA-256 {SYSMAP_SHA256[:16]}...: {len(calls)} initcall entries, {len(names)} "
          f"distinct functions")
    for label, cl in (("pre-r4b snapshot", pre), ("this tree", now)):
        c = Counter(cl.values())
        print(f"  classification on a line without tgos.mode=protected, {label:16}: " + ", ".join(f"{k} {c[k]}" for k in
              ("disables", "security", "harmless", "unknown")))
    print("  changed by round 4b: " + ", ".join(f"{n} ({pre[n]} -> {now[n]})" for n in names if now[n] != pre[n]))

    print("\n== 1. Sysctls the protected line measures (data/protected-kargs.conf): who registers them")
    measured_keys = [line.split("=")[0].removeprefix("sysctl.") for line in
                     (REPO / "data/protected-kargs.conf").read_text().splitlines() if line.startswith("sysctl.")]
    for key in measured_keys:
        regs = measured.SYSCTL_REGISTRARS[key]                               # KeyError: a measured sysctl is not covered
        leaf = key.rsplit(".", 1)[1]
        table = [f"{f.name.removeprefix('linux-v7.3.5_')}:{i + 1}" for f in sorted(SRC.glob("linux-v7.3.5_*.c"))
                 for i, line in enumerate(f.read_text(errors="replace").splitlines())
                 if re.search(rf'procname\s*=\s*"{leaf}"', line)]
        who = "; ".join(f"{r} ({LEVELS[by_name[r][0][0]]}), now {now[r]}, pre-r4b {pre[r]}" for r in regs) or \
            "yama_init -> yama_init_sysctl, from security_init() in start_kernel(): no initcall"
        print(f"  {key:34} table {', '.join(table)}; registered by {who}")

    print("\n== 2. Every name of the two tables: an initcall of this kernel, at the same line of the v7.3.5 source")
    ok = True
    for title, table in (("IMA_DEPENDENCY_INITCALLS", measured.IMA_DEPENDENCY_INITCALLS),
                         ("SECURITY_INITCALLS", measured.SECURITY_INITCALLS),
                         ("HARMLESS_INITCALLS (accepted; acpi_cpufreq_init is the init function of a module)",
                          sorted(measured.HARMLESS_INITCALLS - {"acpi_cpufreq_init"}))):
        print(f"  {title}")
        for fn in table:
            for lv, obj, line, _ in by_name.get(fn, []):
                hits = [s for s in sites.get(fn, []) if s[1] == line]
                where = "; ".join(f"{f}:{n} {m}" for f, n, m in hits) or "NO v7.3.5 SOURCE LINE MATCHES"
                ok &= bool(hits)
                print(f"    {fn:30} {LEVELS[lv]:18} System.map {obj}:{line:<5} = {where}  now {now[fn]}, pre-r4b {pre[fn]}")
            if fn not in by_name:
                ok = False
                print(f"    {fn:30} NOT AN INITCALL OF THIS KERNEL")
    print(f"  all names proven: {ok}")

    print("\n== 3. Completeness: every initcall of the security-relevant objects is classified (security or disables)")
    missing = []
    for area, objs in RELEVANT_OBJECTS.items():
        fns = sorted({c[3] for c in calls if c[1] in objs})
        bad = [f for f in fns if now[f] not in ("security", "disables")]
        missing += bad
        print(f"  {area}: {len(fns)} initcalls, not classified: {bad or 'none'}; not classified before round 4b: "
              f"{[f for f in fns if pre[f] not in ('security', 'disables')] or 'none'}")
    bpf = sorted({c[3] for c in calls if "bpf" in c[3] or "btf" in c[3] or c[1] in ("trampoline", "helpers")})
    print(f"  BPF (EAC-8): {len(bpf)} initcalls with bpf/btf in their name or built from trampoline.o/helpers.o, not "
          f"classified: {[f for f in bpf if now[f] not in ('security', 'disables')] or 'none'}")
    print(f"  complete: {not missing}")

    print("\n== 4. Names the kernel compares: aliases at the address of a listed or harmless initcall")
    listed = set(measured.IMA_DEPENDENCY_INITCALLS) | set(measured.SECURITY_INITCALLS) | measured.HARMLESS_INITCALLS
    al = {n: a for n, a in aliases(listed).items() if a}
    print(f"  {al or 'none: for every listed name kallsyms finds exactly that name'}")
    dup = {n: [(c[1], c[2]) for c in by_name[n]] for n in sorted(measured.HARMLESS_INITCALLS) if len(by_name.get(n, [])) > 1}
    print(f"  harmless names that are the initcall of more than one object: {dup or 'none'}; not built in (module init): "
          f"{sorted(n for n in measured.HARMLESS_INITCALLS if n not in by_name)}")

    print("\n== 5. Everything classified by a name fragment only (wording; K-6 counts unknown names as well)")
    frag = [f for f in names if now[f] == "security" and f not in measured.SECURITY_INITCALLS]
    print(f"  {len(frag)}: " + " ".join(frag))
    unknown = [f for f in names if now[f] == "unknown"]
    print(f"\n== 6. Unknown to TGOS ({len(unknown)}; counted by K-6 like the others because they are not known to be harmless)")
    print("  " + " ".join(unknown))


if __name__ == "__main__":
    main()
