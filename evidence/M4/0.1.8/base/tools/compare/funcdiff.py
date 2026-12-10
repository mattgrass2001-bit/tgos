#!/usr/bin/env python3
"""TGOS 0.1.8 base move, plan step 3: which functions of the kernel changed their machine code, old -> new.

  python3 -B -I funcdiff.py OLD_VMLINUX OLD_SYSTEM_MAP NEW_VMLINUX NEW_SYSTEM_MAP OUT_LIST [FUNCTION ...]

objdump -d disassembles .text, .init.text and .exit.text of each (decompressed, stripped) vmlinux once. Each instruction
belongs to the System.map symbol at or before its address (__pfx_/__cfi_ padding symbols are boundaries, not compared).
Two hashes per function, over its instructions in order:
  exact: absolute kernel addresses (also as sign-extended 32-bit displacements such as -0x7d2c2e00(%rcx)), RIP-relative
         displacements and %gs: per-CPU offsets become placeholders, objdump's
         <...> and # comments go, trailing nop/int3 padding is dropped. A moved function stays the same; another struct
         offset, immediate, register or instruction is a change.
  shape: the same, and also every memory displacement (0x398(%rax) -> D(%rax)) and every nop goes. A struct that grew
         changes "exact" in every function that reads it, but not "shape"; a change of logic or of a constant changes both.
A function is compared by its name (with its occurrence number). Prints the counts, the "shape" changes whose names
concern TGOS (WATCH), and the state of each FUNCTION named on the command line (with the first lines of the diff of its
normalized instructions, displacements kept, when it is not the same); OUT_LIST gets every name that is not the
same: S = shape changed, E = only offsets changed, - = only old, + = only new. Reads the four files; writes only OUT_LIST.
"""
import bisect
import difflib
import hashlib
import re
import subprocess
import sys
from pathlib import Path

INSN = re.compile(r"^\s*([0-9a-f]{16}):\t(.*)$")
SUBS = [(re.compile(r"\s*<[^>]*>"), ""), (re.compile(r"\s+#.*$"), ""), (re.compile(r"-?0x[0-9a-f]+\(%rip\)"), "REL(%rip)"),
        (re.compile(r"%gs:-?0x[0-9a-f]+"), "%gs:PCPU"), (re.compile(r"(0x)?ffffffff[0-9a-f]{8}\b"), "ADDR"),
        (re.compile(r"-0x[4-7][0-9a-f]{7}\b"), "ADDR"),           # a kernel address as a sign-extended 32-bit displacement (-0x7d2c2e00(%rcx))
        (re.compile(r"\s+"), " ")]
DISP = re.compile(r"-?0x[0-9a-f]+\(")
PAD = re.compile(r"^(nop[wlq]?( .*)?|cs nop[wlq]?.*|int3|xchg %ax,%ax|data16.*|\(bad\))$")
WATCH = re.compile(r"iommu|amd_vi|ivrs|ivhd|dmar|intel_pasid|lockdown|locked_down|security_|_lsm|lsm_|bpf_lsm|^ima_|_ima_|evm_|ipe_|integrity|"
                   r"kexec|module_sig|mod_verify|verify_pkcs7|pkcs7|x509|asymmetric|keyring|load_uefi|moklist|mok_|tpm|^efi|_efi|"
                   r"parse_args|next_arg|parse_early|setup_arch|early_param|bootconfig|^xbc_|kaslr|randomize|yama|landlock|selinux|"
                   r"perf_event_open|kptr|dmesg|devmem|mem_open|init_on_|mitigat|spectre|retbleed|srso|^its_|^tsa_|pti_|sysctl_kexec|"
                   r"module_load|load_module|init_module|finit_module|sig_enforce", re.I)


class Fn:
    __slots__ = ("exact", "shape", "pending", "lines")

    def __init__(self, keep: bool = False):
        self.exact, self.shape, self.pending = hashlib.sha256(), hashlib.sha256(), []
        self.lines = [] if keep else None              # the normalized instructions, kept only for the functions asked for


def symbols(path: Path) -> tuple[list[int], list[str]]:
    rows = []
    for line in path.read_text().splitlines():
        parts = line.split()
        if len(parts) == 3 and parts[1] in "tTwW":
            rows.append((int(parts[0], 16), parts[2]))
    rows.sort()
    return [a for a, _ in rows], [n for _, n in rows]


def hashes(vmlinux: Path, sysmap: Path, keep: set[str], kept: dict[str, list[str]]) -> dict[str, tuple[str, str]]:
    addrs, names = symbols(sysmap)
    out: dict[str, tuple[str, str]] = {}
    seen: dict[str, int] = {}
    cur, fn, count = None, None, 0

    def close():
        if cur is not None and not cur.startswith(("__pfx_", "__cfi_")):
            n = seen.get(cur, 0)
            seen[cur] = n + 1
            key = cur if n == 0 else f"{cur}#{n + 1}"
            out[key] = (fn.exact.hexdigest(), fn.shape.hexdigest())
            if fn.lines is not None:
                kept[key] = fn.lines

    cmd = ["objdump", "-d", "--no-show-raw-insn", "-w", "-j", ".text", "-j", ".init.text", "-j", ".exit.text", str(vmlinux)]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, text=True, errors="replace", bufsize=1 << 20)
    for line in proc.stdout:
        m = INSN.match(line)
        if not m:
            continue
        addr = int(m.group(1), 16)
        i = bisect.bisect_right(addrs, addr) - 1
        sym = names[i] if i >= 0 else "?"
        if sym != cur or (i >= 0 and addrs[i] == addr):          # another symbol, or the start of the next one of the same name
            close()
            cur, fn = sym, Fn(sym.split(".")[0] in keep)
        text = m.group(2)
        for rx, rep in SUBS:
            text = rx.sub(rep, text)
        text = text.strip()
        if PAD.match(text):
            fn.pending.append(text)
            continue
        for p in fn.pending:                                      # padding inside the function counts for "exact" only
            fn.exact.update(p.encode() + b"\n")
        fn.pending = []
        fn.exact.update(text.encode() + b"\n")
        fn.shape.update(DISP.sub("D(", text).encode() + b"\n")
        if fn.lines is not None:
            fn.lines.append(text)
        count += 1
    close()
    proc.wait()
    print(f"  $ {' '.join(cmd)}\n    {count} instructions in {len(out)} functions (objdump exit status {proc.returncode})")
    return out


def main() -> int:
    old_v, old_m, new_v, new_m, out_list = map(Path, sys.argv[1:6])
    asked = sys.argv[6:]
    kept_old: dict[str, list[str]] = {}
    kept_new: dict[str, list[str]] = {}
    old, new = hashes(old_v, old_m, set(asked), kept_old), hashes(new_v, new_m, set(asked), kept_new)
    both = old.keys() & new.keys()
    same = [k for k in both if old[k] == new[k]]
    shape = sorted(k for k in both if old[k][1] != new[k][1])
    offsets = sorted(k for k in both if old[k][0] != new[k][0] and old[k][1] == new[k][1])
    gone, added = sorted(old.keys() - new.keys()), sorted(new.keys() - old.keys())
    print(f"functions: old {len(old)}, new {len(new)}, in both {len(both)}: same machine code {len(same)}, only offsets changed {len(offsets)}, "
          f"shape changed {len(shape)}; only old {len(gone)}, only new {len(added)}")
    with open(out_list, "w") as f:
        f.write(f"# funcdiff.py {old_v} -> {new_v}: S = shape changed, E = only offsets changed, - = only old, + = only new\n")
        for tag, items in (("S", shape), ("E", offsets), ("-", gone), ("+", added)):
            for k in items:
                f.write(f"{tag} {k}\n")
    for title, items in (("shape changed", shape), ("only old", gone), ("only new", added)):
        hits = [k for k in items if WATCH.search(k)]
        print(f"{title}, names that concern TGOS (WATCH in funcdiff.py): {len(hits)}")
        for k in hits:
            print(f"  {k}")
    if asked:
        print("functions asked for:")
        for name in asked:
            ks = sorted(k for k in old.keys() | new.keys() if k == name or k.startswith(name + ".") or k.startswith(name + "#"))
            for k in ks or [name]:
                state = ("absent from both" if k not in old and k not in new else "only new" if k not in old else "only old" if k not in new
                         else "same machine code" if old[k] == new[k] else "only offsets changed" if old[k][1] == new[k][1] else "SHAPE CHANGED")
                print(f"  {k}: {state}" + (f" ({len(kept_old.get(k, []))} -> {len(kept_new.get(k, []))} instructions)" if k in old and k in new else ""))
                if state != "same machine code" and k in kept_old and k in kept_new:
                    d = list(difflib.unified_diff(kept_old[k], kept_new[k], "old", "new", n=1, lineterm=""))[2:]
                    for line in d[:30]:
                        print(f"      {line}")
                    if len(d) > 30:
                        print(f"      ... {len(d) - 30} more diff lines")
    amd = sorted(k for k in both if re.match(r"(amd_iommu|__amd_iommu|amd_ir_|iommu_v1_|iommu_v2_|ivrs|amd_iommufd)", k))
    print(f"AMD IOMMU driver functions by name prefix (amd_iommu*, amd_ir_*, iommu_v1_*, iommu_v2_*, ivrs*, amd_iommufd*) in both: {len(amd)}; "
          f"same {sum(old[k] == new[k] for k in amd)}, only offsets {sum(old[k][0] != new[k][0] and old[k][1] == new[k][1] for k in amd)}, "
          f"shape changed {sum(old[k][1] != new[k][1] for k in amd)}: {[k for k in amd if old[k][1] != new[k][1]]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
