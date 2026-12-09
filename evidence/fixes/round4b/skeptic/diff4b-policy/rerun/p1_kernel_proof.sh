#!/bin/bash
# What microcode.amd_sha_check=, dis_ucode_ldr, microcode=, noapic, nosmp, maxcpus=0 and page_poison= do in the TGOS kernel
# (vmlinux + System.map of 7.3.5-ogc3.1.fc45 from localhost/tgos:dev2, extracted in round 4b), from its own machine code.
K=/srv/tgos-lab/r4b-verdict/kernel; cd $K || exit 1
python3 - <<'PY'
import re, struct, subprocess
img = open('vmlinux', 'rb').read()
shoff = struct.unpack_from('<Q', img, 0x28)[0]; es, n, _ = struct.unpack_from('<HHH', img, 0x3A)
secs = [struct.unpack_from('<IIQQQQIIQQ', img, shoff + i * es) for i in range(n)]
def s(va):
    for x in secs:
        if x[1] != 8 and x[3] and x[3] <= va < x[3] + x[5]:
            p = x[4] + va - x[3]; b = img[p:p + 130].split(b'\0')[0]
            return b.decode('latin-1') if b and all(32 <= c < 127 or c in (1, 10) for c in b) else None
syms = {}; order = []
for l in open('System.map'):
    a, t, name = l.split(None, 2); a = int(a, 16); name = name.strip()
    syms.setdefault(a, name)
    if t in 'tTwW': order.append(a)
order = sorted(set(order)); byname = {}
for a, name in syms.items(): byname.setdefault(name, a)
for l in open('System.map'):
    a, t, name = l.split(None, 2); byname.setdefault(name.strip(), int(a, 16))
def dis(fn, limit):
    a = byname[fn]; b = next(x for x in order if x > a)
    out = subprocess.run(['objdump', '-d', '--no-show-raw-insn', f'--start-address={a}', f'--stop-address={b}', 'vmlinux'], capture_output=True, text=True).stdout
    print(f'== {fn}'); k = 0
    for l in out.splitlines():
        m = re.match(r'(ffffffff[0-9a-f]{8}):\s+(.*)', l)
        if not m: continue
        ins, note = m.group(2), ''
        for h in re.findall(r'0x(ffffffff[0-9a-f]{8})', ins):
            v = int(h, 16)
            note = ('  ; <' + syms[v] + '>') if v in syms and not note else note
            if not (v in syms) and s(v): note = '  ; "' + s(v).strip('\x01').strip() + '"'
        if note or re.match(r'(cmp|test|j|movb|movl|mov +\$0x[0-9a-f]{1,3},)', ins):
            print('  ', m.group(1)[8:], ins.split('#')[0].strip()[:60], note); k += 1
            if k >= limit: print('   ...'); break
dis('load_ucode_bsp', 26)
dis('load_ucode_amd_bsp', 22)
dis('verify_sha256_digest', 30)
dis('find_blobs_in_containers', 26)
print('ucode_path strings:', sorted(set(m.group(0).decode() for m in re.finditer(rb'kernel/x86/microcode/[A-Za-z]+\.bin', img))))
dis('parse_noapic', 4); dis('nosmp', 4); dis('maxcpus', 5); dis('disable_ioapic_support', 4); dis('enable_IR_x2apic', 5)
PY
echo "== page_poison= and init_on_alloc (Linux v7.3.5 mm/mm_init.c; CONFIG_PAGE_POISONING=y, CONFIG_INIT_ON_ALLOC_DEFAULT_ON=y in the TGOS config)"
grep -nE 'CONFIG_PAGE_POISONING=|CONFIG_INIT_ON_ALLOC_DEFAULT_ON=' config
sed -n '2486,2499p' ../src/linux-v7.3.5_mm_mm_init.c
echo "== what the mitigations say without microcode (Linux v7.3.5 bugs.c)"
grep -nE '"Vulnerable.*[Nn]o microcode|UCODE_NEEDED\]' ../src/linux-v7.3.5_arch_x86_kernel_cpu_bugs.c | head -20
