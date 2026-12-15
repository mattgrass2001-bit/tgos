# Review findings M3 and M5: VFIO's no-IOMMU mode under lockdown. Run without an IOMMU device.
echo "group of $BDF: '$(grp $BDF)'"
echo 1 > /sys/module/vfio/parameters/enable_unsafe_noiommu_mode && echo "no-IOMMU mode switched on"
echo vfio-pci > /sys/bus/pci/devices/$BDF/driver_override
echo "$BDF" > /sys/bus/pci/drivers/e1000e/unbind
echo "$BDF" > /sys/bus/pci/drivers_probe
echo "driver now: $(basename $(readlink /sys/bus/pci/devices/$BDF/driver))"
echo "group of $BDF now: '$(grp $BDF)'"; types
ls /dev/vfio/
finish
