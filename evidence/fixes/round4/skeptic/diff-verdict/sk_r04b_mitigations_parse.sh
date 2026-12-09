#!/usr/bin/bash
# Skeptic (diff-verdict DV-R04b): how the TGOS 0.1.1 kernel parses mitigations= (disassembly of
# mitigations_parse_cmdline, read-only from localhost/tgos:dev2). Question: does a value that merely STARTS with "off"
# (e.g. mitigations=off,no_cross_thread) switch every mitigation off, while K-6 only matches the exact value "off"?
set -uo pipefail
IMG=localhost/tgos:dev2
W=$(mktemp -d /tmp/sk-r04m.XXXXXX); trap 'rm -rf "$W"' EXIT
run() { timeout 300 podman run --rm --pull=never --network=none "$IMG" "$@"; }
KV=$(run ls /usr/lib/modules | head -1)
run cat /usr/lib/modules/$KV/vmlinuz > "$W/vmlinuz"
run cat /usr/lib/modules/$KV/System.map > "$W/System.map"
off=$(python3 -c 'import sys; print(open(sys.argv[1], "rb").read().index(bytes.fromhex("28b52ffd")))' "$W/vmlinuz")
tail -c +$((off + 1)) "$W/vmlinuz" | zstd -dc -q > "$W/vmlinux" 2>/dev/null
start=$(awk -v f="${FN:-mitigations_parse_cmdline}" '$3==f{print $1}' "$W/System.map")
stop=$(sort "$W/System.map" | awk -v s="$start" '$1>s{print $1; exit}')
echo "kernel $KV: ${FN:-mitigations_parse_cmdline} 0x$start .. 0x$stop"
objdump -d --no-show-raw-insn --start-address=0x$start --stop-address=0x$stop "$W/vmlinux" > "$W/dis"
for a in $(grep -o -E 'call +0x[0-9a-f]+' "$W/dis" | awk '{print $2}' | sort -u); do
  printf '  call %s = %s\n' "$a" "$(awk -v x="${a#0x}" '$1==x{print $3}' "$W/System.map" | head -1)"
done
echo "--- string arguments loaded before each strncmp (address -> text), and the length register:"
python3 - "$W/vmlinux" "$W/dis" <<'PY'
import re, subprocess, sys
vm, dis = sys.argv[1], open(sys.argv[2]).read().splitlines()
# map virtual address -> file offset with the ELF program headers
ph = subprocess.run(["readelf", "-lW", vm], capture_output=True, text=True).stdout
segs = [(int(m.group(2), 16), int(m.group(1), 16), int(m.group(3), 16)) for m in
        re.finditer(r"LOAD\s+(0x[0-9a-f]+)\s+(0x[0-9a-f]+)\s+0x[0-9a-f]+\s+(0x[0-9a-f]+)", ph)]
data = open(vm, "rb").read()
def cstr(va):
    for vaddr, off, size in segs:
        if vaddr <= va < vaddr + size:
            o = off + (va - vaddr)
            return data[o:data.index(b"\0", o)].decode("latin-1")
    return None
for line in dis:
    m = re.search(r"(?:mov|lea)\s+\$?0x(ffffffff[0-9a-f]+)(?:\(%rip\))?,%r(si|di)|#\s+0x(ffffffff[0-9a-f]+)", line)
    if m:
        va = int(m.group(1) or m.group(3), 16)
        s = cstr(va)
        if s and s.isprintable() and 2 <= len(s) <= 40:
            print(f"  {line.split(':')[0].strip()}: {s!r}")
    m2 = re.search(r"mov\s+\$0x([0-9a-f]+),%edx", line)
    if m2:
        print(f"  {line.split(':')[0].strip()}: length/count register edx = {int(m2.group(1), 16)}")
PY
echo "--- full disassembly of ${FN:-mitigations_parse_cmdline}:"
sed -n '/>:/,$p' "$W/dis" | sed 's/^ *//' | head -70
# a table of option names referenced by RIP-relative or absolute addresses: print the strings it points at
python3 - "$W/vmlinux" "$W/dis" <<'PY'
import re, subprocess, sys
vm, dis = sys.argv[1], open(sys.argv[2]).read()
ph = subprocess.run(["readelf", "-lW", vm], capture_output=True, text=True).stdout
segs = [(int(m.group(2), 16), int(m.group(1), 16), int(m.group(3), 16)) for m in
        re.finditer(r"LOAD\s+(0x[0-9a-f]+)\s+(0x[0-9a-f]+)\s+0x[0-9a-f]+\s+(0x[0-9a-f]+)", ph)]
data = open(vm, "rb").read()
def off(va):
    for vaddr, o, size in segs:
        if vaddr <= va < vaddr + size:
            return o + (va - vaddr)
def cstr(va):
    o = off(va)
    return None if o is None else data[o:data.index(b"\0", o)].decode("latin-1")
for va in sorted({int(x, 16) for x in re.findall(r"0x(ffffffff8[0-9a-f]{7})", dis)}):
    s = cstr(va)
    if s and 2 <= len(s) <= 40 and s.isprintable():
        print(f"  string at 0x{va:x}: {s!r}")
    else:   # maybe a table of pointers: show the strings of the first few 16-byte entries
        o = off(va)
        if o is None:
            continue
        for i in range(0, 64, 8):
            p = int.from_bytes(data[o + i:o + i + 8], "little")
            if p >> 32 == 0xffffffff:
                t = cstr(p)
                if t and 2 <= len(t) <= 40 and t.isprintable():
                    print(f"  table 0x{va:x}+{i}: -> {t!r}")
PY
# The option table the loop above walks: entry i at (int32)-0x7d5ca6a0 + 16*i = {u32 cpu_mitigations value, pad, char *name}
python3 - "$W/vmlinux" <<'PY'
import re, subprocess, sys
vm = sys.argv[1]
ph = subprocess.run(["readelf", "-lW", vm], capture_output=True, text=True).stdout
segs = [(int(m.group(2), 16), int(m.group(1), 16), int(m.group(3), 16)) for m in
        re.finditer(r"LOAD\s+(0x[0-9a-f]+)\s+(0x[0-9a-f]+)\s+0x[0-9a-f]+\s+(0x[0-9a-f]+)", ph)]
data = open(vm, "rb").read()
def off(va):
    for vaddr, o, size in segs:
        if vaddr <= va < vaddr + size:
            return o + (va - vaddr)
def cstr(va):
    o = off(va)
    return data[o:data.index(b"\0", o)].decode("latin-1")
base = (1 << 64) - 0x7d5ca6a0
if off(base) is not None:
    for i in range(3):
        o = off(base + 16 * i)
        val = int.from_bytes(data[o:o + 4], "little")
        name = cstr(int.from_bytes(data[o + 8:o + 16], "little"))
        print(f"  option table entry {i}: name={name!r} -> cpu_mitigations={val} (matched with strncmp(arg, name, strlen(name)): a PREFIX)")
PY
echo "--- every access to cpu_mitigations (0xffffffff834eea40, written by mitigations_parse_global_opt) in this function:"
grep -n '834eea40' "$W/dis" | sed 's/^ *//' || echo "  (none)"
echo "--- every call to _printk (error paths) and what follows (no write-back of cpu_mitigations on error):"
grep -n -A3 'call   0xffffffff81218110' "$W/dis" | sed 's/^ *//' | head -20
