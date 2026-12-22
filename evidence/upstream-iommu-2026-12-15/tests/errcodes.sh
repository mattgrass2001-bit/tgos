# Review finding M6: error codes for a writer that is uid 0 without CAP_SYS_RAWIO, and for an unknown string.
echo "$BDF" > /sys/bus/pci/drivers/e1000e/unbind
G=$(grp $BDF); echo "e1000e group $G"
for t in identity auto bogus DMA-FQ DMA; do dropcap /sys/kernel/iommu_groups/$G/type $t; done
settype $G bogus
finish
