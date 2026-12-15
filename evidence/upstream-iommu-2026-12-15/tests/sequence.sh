# Runs A to F: unbind e1000e, then write identity, auto, DMA-FQ, DMA and identity to its group's type file.
G=$(grp $BDF)
if [ -n "$G" ]; then
  echo "group: $G type before: $(cat /sys/kernel/iommu_groups/$G/type)"
  echo "$BDF" > /sys/bus/pci/drivers/e1000e/unbind && echo "unbound driver"
  for t in identity auto DMA-FQ DMA identity; do settype $G $t; done
else
  echo "no iommu group for the device"; types
fi
finish
