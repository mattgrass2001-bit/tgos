X=$QEMU          # an unpacked QEMU 8.2.2
export LD_LIBRARY_PATH=$X/usr/lib/x86_64-linux-gnu:$X/lib/x86_64-linux-gnu QEMU_MODULE_DIR=$X/usr/lib/x86_64-linux-gnu/qemu
rm -f mon out.log con.log
timeout ${1:-500} $X/usr/bin/qemu-system-x86_64 -L $X/usr/share/qemu -L $X/usr/share/seabios -L $X/usr/lib/ipxe/qemu -machine q35 -accel tcg,thread=multi -cpu max -smp 2 -m 2048 -display none -no-reboot \
 -global ICH9-LPC.disable_s3=1 -kernel $BASE/usr/lib/modules/7.3.9-ogc1.1.fc45.x86_64/vmlinuz -initrd ird.gz -append "console=ttyS0 selinux=0 audit=0 mitigations=off systemd.show_status=false" \
 -virtfs local,path=$BASE,security_model=none,readonly=on,mount_tag=base,multidevs=remap -nic none -serial file:con.log -serial file:out.log -monitor unix:mon,server,nowait
