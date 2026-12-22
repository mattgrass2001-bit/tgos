#!/bin/busybox sh
# The start of every test's /init (E-109). build-initramfs.sh appends one test from this folder.
/bin/busybox --install -s /bin
export PATH=/bin
mount -t proc proc /proc
mount -t sysfs sysfs /sys
mount -t devtmpfs dev /dev 2>/dev/null
mount -t securityfs securityfs /sys/kernel/security
echo "=== TGOS-TEST BEGIN"
echo "cmdline: $(cat /proc/cmdline)"
echo "kernel: $(uname -r) $(cat /proc/version | cut -d'#' -f2 | cut -c1-40)"
echo "lockdown: $(cat /sys/kernel/security/lockdown 2>&1)"
BDF=$(ls /sys/bus/pci/drivers/e1000e 2>/dev/null | grep '^0000:' | head -1)
echo "e1000e device: ${BDF:-none}"
IMA=/sys/kernel/security/ima/ascii_runtime_measurements
FULL_LOG=1
grp() { basename "$(readlink /sys/bus/pci/devices/$1/iommu_group 2>/dev/null)" 2>/dev/null; }
types() { for g in /sys/kernel/iommu_groups/*; do echo "  group ${g##*/}: $(cat $g/type 2>&1), devices: $(ls $g/devices | tr '\n' ' ')"; done; }
recs() { grep ' iommu-state' $IMA; }
nrecs() { grep -c ' iommu-state' $IMA; }
settype() {
  if echo "$2" > /sys/kernel/iommu_groups/$1/type 2>/tmp/err; then r=ok; else r="refused: $(cat /tmp/err)"; fi
  echo "write $2 to group $1: $r -> type now $(cat /sys/kernel/iommu_groups/$1/type)"
}
finish() {
  sleep 1 # records are taken from a work item
  echo "--- lockdown messages"; dmesg | grep -i "lockdown" | sed 's/^\[[ 0-9.]*\] //'
  echo "--- kernel problems (lockdep, warnings, hung tasks, refused IMA records)"
  dmesg | grep -iE "lockdep|circular|recursive|WARNING|BUG:|blocked for more|Call Trace|errno=-17" | head -40
  echo "--- IMA log, iommu entries ($(nrecs))"
  if [ "$FULL_LOG" = 1 ]; then recs; echo "--- full IMA log"; cat $IMA; else recs | tail -2; fi
  echo "pcr10-sha1: $(cat /sys/class/tpm/tpm0/pcr-sha1/10 2>&1)"
  echo "=== TGOS-TEST END"
  poweroff -f
}
