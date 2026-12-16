# Review finding Low 1: a write that does not change the type must not add a record.
G=$(grp $BDF); echo "$BDF" > /sys/bus/pci/drivers/e1000e/unbind
T=$(cat /sys/kernel/iommu_groups/$G/type); echo "group $G type $T"
sleep 1; n=$(nrecs)
i=0; while [ $i -lt 200 ]; do echo $T > /sys/kernel/iommu_groups/$G/type; echo auto > /sys/kernel/iommu_groups/$G/type; i=$((i+1)); done
sleep 1; echo "records after 200 writes of '$T' and 200 of 'auto': $(nrecs) (before: $n)"
settype $G DMA-FQ; sleep 1; echo "records after one real change: $(nrecs)"
finish
