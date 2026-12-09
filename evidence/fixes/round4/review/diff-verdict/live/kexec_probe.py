#!/usr/bin/python3
"""diff-verdict live (guest, root): can this boot kexec_file_load() the distribution-signed kernel? EPERM means kexec is
disabled (kernel.kexec_load_disabled=1). On success the loaded image is unloaded again (KEXEC_FILE_UNLOAD) - nothing is
executed."""
import ctypes
import os
import platform

SYS_kexec_file_load = 320                   # x86_64
KEXEC_FILE_UNLOAD = 0x1
libc = ctypes.CDLL(None, use_errno=True)
rel = platform.release()
kfd = os.open(f"/boot/vmlinuz-{rel}", os.O_RDONLY)
ifd = os.open(f"/boot/initramfs-{rel}.img", os.O_RDONLY)
cmd = open("/proc/cmdline", "rb").read().strip() + b"\0"
buf = ctypes.create_string_buffer(cmd)
r = libc.syscall(ctypes.c_long(SYS_kexec_file_load), ctypes.c_long(kfd), ctypes.c_long(ifd), ctypes.c_ulong(len(cmd)),
                 buf, ctypes.c_ulong(0))
err = ctypes.get_errno()
loaded = open("/sys/kernel/kexec_loaded").read().strip()
print(f"kexec_file_load(/boot/vmlinuz-{rel}, initramfs, /proc/cmdline) = {r} ({os.strerror(err) if r else 'loaded'}); "
      f"/sys/kernel/kexec_loaded={loaded}")
if r == 0:
    u = libc.syscall(ctypes.c_long(SYS_kexec_file_load), ctypes.c_long(-1), ctypes.c_long(-1), ctypes.c_ulong(0), None,
                     ctypes.c_ulong(KEXEC_FILE_UNLOAD))
    print(f"unloaded again: rc={u}, /sys/kernel/kexec_loaded={open('/sys/kernel/kexec_loaded').read().strip()}")
