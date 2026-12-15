#!/bin/busybox sh
/bin/busybox --install -s /bin
export PATH=/bin
mount -t proc proc /proc
mount -t sysfs sysfs /sys
mount -t devtmpfs dev /dev 2>/dev/null
mount -t securityfs securityfs /sys/kernel/security
echo "=== TGOS-TEST BEGIN"
echo "cmdline: $(cat /proc/cmdline)"
echo "kernel: $(uname -r)"
echo "lockdown: $(cat /sys/kernel/security/lockdown 2>&1)"
BDF=$(ls /sys/bus/pci/drivers/e1000e 2>/dev/null | grep '^0000:' | head -1)
echo "e1000e device: ${BDF:-none}"
if [ -n "$BDF" ] && [ -e /sys/bus/pci/devices/$BDF/iommu_group ]; then
  G=$(basename $(readlink /sys/bus/pci/devices/$BDF/iommu_group))
  echo "group: $G type before: $(cat /sys/kernel/iommu_groups/$G/type)"
  echo "$BDF" > /sys/bus/pci/drivers/e1000e/unbind && echo "unbound driver"
  for t in identity auto DMA-FQ DMA identity; do
    if echo "$t" > /sys/kernel/iommu_groups/$G/type 2>/tmp/err; then r=ok; else r="refused: $(cat /tmp/err)"; fi
    echo "write $t: $r -> type now $(cat /sys/kernel/iommu_groups/$G/type)"
  done
else
  echo "no iommu group for the device"
fi
echo "--- lockdown messages"
dmesg | grep -i "lockdown" | sed 's/^\[[ 0-9.]*\] //'
echo "--- IMA log, iommu entries"
grep -c . /sys/kernel/security/ima/ascii_runtime_measurements 2>&1 | sed 's/^/entries: /'
grep ' iommu-state' /sys/kernel/security/ima/ascii_runtime_measurements 2>&1
echo "--- full IMA log"
cat /sys/kernel/security/ima/ascii_runtime_measurements 2>&1
echo "pcr10-sha1: $(cat /sys/class/tpm/tpm0/pcr-sha1/10 2>&1)"
echo "=== TGOS-TEST END"
poweroff -f
