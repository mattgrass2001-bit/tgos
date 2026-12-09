#!/bin/bash
# Skeptic diff4b-policy: upstream sources used to check the findings independently (text only, never executed), with provenance.
set -u
OUT=/srv/tgos-lab/r4b-skeptic-policy/src; mkdir -p "$OUT"
LOG=/srv/tgos-lab/repo/evidence/fixes/round4b/skeptic/diff4b-policy/fetch_sources.log
echo "fetched $(date -u +%FT%TZ)" >> "$LOG"
get() { local name="$1" url="$2" code; [ -s "$OUT/$name" ] && return
  code=$(curl -sS -L --max-time 90 -o "$OUT/$name" -w '%{http_code}' "$url")
  printf '%s %s %s %s %s\n' "$code" "$(stat -c %s "$OUT/$name" 2>/dev/null)" "$(sha256sum "$OUT/$name" | cut -c1-64)" "$name" "$url" >> "$LOG"; }
K='https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/plain'
for f in arch/x86/kernel/cpu/microcode/amd.c arch/x86/kernel/cpu/microcode/core.c arch/x86/kernel/cpu/microcode/intel.c \
         arch/x86/kernel/apic/apic.c arch/x86/kernel/apic/io_apic.c arch/x86/kernel/smpboot.c kernel/smp.c \
         arch/x86/kernel/cpu/amd.c mm/page_poison.c Documentation/admin-guide/kernel-parameters.txt \
         Documentation/arch/x86/microcode.rst; do
  get "linux-v7.3.5_$(echo $f | tr / _)" "$K/$f?h=v7.3.5"
done
for t in v6.12 v6.13 v6.14; do get "linux-${t}_arch_x86_kernel_cpu_microcode_amd.c" "$K/arch/x86/kernel/cpu/microcode/amd.c?h=$t"; done
Y='https://raw.githubusercontent.com/systemd/systemd/v262'
for f in src/import/import-generator.c src/sysext/sysext.c man/systemd-import-generator.xml man/kernel-command-line.xml man/systemd-sysext.xml \
         units/systemd-sysext.service units/systemd-confext.service; do
  get "systemd-v262_$(echo $f | tr / _)" "$Y/$f"
done
get linux-commit-50cef76d5cb0.patch "https://git.kernel.org/pub/scm/linux/kernel/git/torvalds/linux.git/patch/?id=50cef76d5cb0e199cda19f026842560f6eedc4f7"
cat "$LOG"
