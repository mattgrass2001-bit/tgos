# Review finding H1, without the sleep: 400 removes and rescans while another task keeps writing the type.
echo 0 > /sys/bus/pci/drivers_autoprobe
echo "$BDF" > /sys/bus/pci/drivers/e1000e/unbind
G=$(grp $BDF); echo "e1000e group $G"
( while :; do echo DMA-FQ > /sys/kernel/iommu_groups/$G/type; echo DMA > /sys/kernel/iommu_groups/$G/type; done ) 2>/dev/null &
W=$!
i=0; while [ $i -lt 400 ]; do echo 1 > /sys/bus/pci/devices/$BDF/remove; echo 1 > /sys/bus/pci/rescan; i=$((i+1)); done
echo "cycles: $i"; kill $W; sleep 10
echo "--- tasks in D state"
for p in /proc/[0-9]*; do s=$(cut -d' ' -f3 $p/stat 2>/dev/null); [ "$s" = D ] && echo "D: $(cat $p/comm) $(cat $p/wchan 2>/dev/null)"; done
FULL_LOG=0
finish
