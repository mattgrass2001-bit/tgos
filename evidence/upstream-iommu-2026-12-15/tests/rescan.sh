# Review finding M1: a remove and rescan changes a group; the record must follow.
G=$(grp $BDF); echo "$BDF" > /sys/bus/pci/drivers/e1000e/unbind
settype $G identity; sleep 1
echo "records before remove: $(nrecs)"
echo 1 > /sys/bus/pci/devices/$BDF/remove; sleep 1
echo "records after remove: $(nrecs)"
echo 1 > /sys/bus/pci/rescan; sleep 1
G=$(grp $BDF)
echo "after rescan: group $G type $(cat /sys/kernel/iommu_groups/$G/type), driver $(basename $(readlink /sys/bus/pci/devices/$BDF/driver))"
echo "records after rescan: $(nrecs)"
finish
