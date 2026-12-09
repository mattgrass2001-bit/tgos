#!/bin/bash
# Round 4c, lead check: boot the TGOS kernel (7.3.5-ogc3.1) directly in QEMU with emulated VT-d (interrupt remapping on) and one extra
# word per boot, and read from its log what the word does. No disk: the kernel stops at "Unable to mount root fs".  VIRTUAL hardware.
# usage (tgos-lab): bash words_boot.sh OUTFILE
set -u
KDIR=/srv/tgos-lab/r4b-verdict/kernel
KERNEL=$KDIR/vmlinuz
OUT=$1
W=$(mktemp -d /srv/tgos-lab/words-boot.XXXX)
trap 'rm -rf "$W"' EXIT
BASE="console=ttyS0,115200 loglevel=7 lockdown=integrity module.sig_enforce=1 intel_iommu=on iommu.strict=1 iommu.passthrough=0 panic=-1"
{
echo "# kernel: $(sha256sum "$KERNEL" | cut -c1-64) ($(strings -n 20 "$KDIR/vmlinux" 2>/dev/null | grep -m1 'Linux version'))"
echo "# qemu: $(qemu-system-x86_64 --version | head -1); base line: $BASE"
echo "# each row: the extra word, then the lines of the boot log that answer the question"
} > "$OUT"
boot() {
  local word=$1
  timeout 60 qemu-system-x86_64 -enable-kvm -machine q35,kernel-irqchip=split -device intel-iommu,intremap=on,caching-mode=on \
    -cpu host -smp 2 -m 1024 -kernel "$KERNEL" -append "$BASE $word" -display none -serial file:"$W/log" -no-reboot -nic none >/dev/null 2>&1
  local rc=$?
  { echo; echo "== ${word:-(no extra word)}   [qemu exit $rc]"
    tr -d '\r' < "$W/log" | grep -a -E "DMAR-IR|IRQ remapping|interrupt remapping|IO-APIC|IOAPIC\[|APIC: (Switch|Keep|Static|Disable)|DMAR: Intel\(R\) Virt|iommu: Default|Tracing: |Lockdown|Kernel is locked|smpboot: (Total|SMP)|smp: Brought|VFS: |Unable to mount|printk: (legacy )?(boot)?console \[" | sed 's/^\[ *[0-9.]*\] //' | awk '!s[$0]++' | head -24 | sed 's/^/   /'
  } >> "$OUT"
}
boot ""
for w in noapic nosmp maxcpus=0 nolapic acpi=noirq pci=noacpi acpi_apic_instance=9 apic=debug nox2apic possible_cpus=1 nr_cpus=1 pci=nomsi nointremap intremap=off; do boot "$w"; done
boot "trace_instance=x@0x10000000:1M"
boot "trace_instance=x^traceoff@0x10000000:1M"
boot "trace_instance=x"
boot "reserve_mem=1M:4096:trace trace_instance=x@trace"
boot "earlyprintk=xmmio32,0x10000000,keep"
boot "earlyprintk=mmio32,0x10000000,keep"
echo "done: $(grep -c '^== ' "$OUT") boots"
