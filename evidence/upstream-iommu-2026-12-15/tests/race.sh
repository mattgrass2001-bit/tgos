# Review finding H1: write a type, then remove the device while the record is being taken.
# Run with the kernel built with a 3 s sleep in the record's work item (see README).
echo "$BDF" > /sys/bus/pci/drivers/e1000e/unbind
G=$(grp $BDF); echo "e1000e group $G type $(cat /sys/kernel/iommu_groups/$G/type)"
( echo DMA > /sys/kernel/iommu_groups/$G/type; echo "writer returned $?" ) &
sleep 0.5
echo "removing $BDF"; echo 1 > /sys/bus/pci/devices/$BDF/remove; echo "remove returned $?"
sleep 20
echo "--- tasks in D state"
for p in /proc/[0-9]*; do s=$(cut -d' ' -f3 $p/stat 2>/dev/null); [ "$s" = D ] && echo "D: $(cat $p/comm) $(cat $p/wchan 2>/dev/null)"; done
FULL_LOG=0
finish
