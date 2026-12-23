#!/usr/bin/env bash
# A machine with /dev/kvm out of a machine without one, for lab/kernel-layer/run.py in a cloud container. LAB ONLY.
#
#   lab/kernel-layer/nested.sh KERNEL_DIR PROGRAM [ARGUMENT...]
#
# KERNEL_DIR is a Bazzite base's usr/lib/modules/VERSION. QEMU computes a PC with an AMD processor (TCG), that kernel starts in it with kvm-amd, sees this machine's files (writable) and runs
# PROGRAM. A kernel of your own does as well: vmlinuz, modules.dep and modules.builtin of its build, with kvm-amd and 9p in it. About ten to twenty times slower than a real processor, so it shows what happens, never how fast. NESTED_CPUS (default 4), NESTED_MEM (MiB, default 4096).
set -euo pipefail
kernel=$(realpath "$1"); shift
work=$(mktemp -d /var/tmp/nested.XXXXXX); trap 'rm -rf -- "$work"' EXIT
mkdir -p "$work"/root/{bin,proc,sys,dev,host}; cp "$(command -v busybox)" "$work/root/bin/busybox"
# the modules in the order in which they can be loaded: modules.dep names what each one needs, the first needed last
for m in fs/9p/9p net/9p/9pnet_virtio arch/x86/kvm/kvm-amd; do
  if grep -qx "kernel/$m\.ko" "$kernel/modules.builtin"; then continue; fi
  for f in $(sed -n "s,^kernel/$m\.ko: *,,p" "$kernel/modules.dep" | tr ' ' '\n' | tac) "kernel/$m.ko"; do
    [[ -e $work/root/$(basename "$f") ]] || { cp "$kernel/$f" "$work/root/"; basename "$f"; }
  done
done >"$work/root/modules"
printf '%q ' "$@" >"$work/program"; echo >>"$work/program"
cat >"$work/root/init" <<'INIT'
#!/bin/busybox sh
/bin/busybox --install -s /bin
mount -t proc p /proc; mount -t sysfs s /sys; mount -t devtmpfs d /dev
while read -r m; do insmod "/$m" || echo "nested: $m was not loaded"; done </modules
mount -t 9p -o trans=virtio,version=9p2000.L,msize=512000,cache=loose host /host
mount --move /proc /host/proc; mount --move /sys /host/sys; mount --move /dev /host/dev; mkdir -p /host/dev/pts /host/dev/shm; mount -t tmpfs t /host/dev/shm; mount -t tmpfs t /host/run
ip link set lo up
work=$(sed -n 's/.*nested_work=\([^ ]*\).*/\1/p' /host/proc/cmdline); cd=$(sed -n 's/.*nested_cd=\([^ ]*\).*/\1/p' /host/proc/cmdline)
ls -l /host/dev/kvm
mount -t tmpfs -o size=1500m t /host/var/tmp/nested.tmp
PATH=/usr/sbin:/usr/bin:/sbin:/bin HOME=/root LC_ALL=C.UTF-8 TMPDIR=/var/tmp/nested.tmp chroot /host /bin/bash -c "cd '$cd' && . '$work/program'; echo \$? >'$work/code'"
sync; poweroff -f
INIT
chmod 755 "$work/root/init"; mkdir -p /var/tmp/nested.tmp
(cd "$work/root"; find . | cpio -o -H newc --quiet | gzip -1) >"$work/initramfs"
qemu-system-x86_64 -machine q35 -accel tcg,thread=multi,tb-size=1024 -cpu max -smp "${NESTED_CPUS:-4}" -m "${NESTED_MEM:-4096}" -nodefaults -display none -serial stdio -no-reboot \
  -kernel "$kernel/vmlinuz" -initrd "$work/initramfs" -append "console=ttyS0 quiet panic=-1 lsm= mitigations=off proc_mem.force_override=always nested_work=$work nested_cd=$PWD" \
  -virtfs local,path=/,mount_tag=host,security_model=none,multidevs=remap </dev/null
exit "$(cat "$work/code" 2>/dev/null || echo 99)"
