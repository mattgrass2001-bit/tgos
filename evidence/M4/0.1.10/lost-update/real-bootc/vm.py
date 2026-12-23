"""vm.py ROOTIMG OUT WORDS SECONDS MEM DISKMB [snapshot]"""
import os, subprocess, sys
from pathlib import Path
S = Path(os.environ["FOLDER"]); base = S / "base/new"                 # the unpacked base (base/new) and an unpacked QEMU (lost/qemu/root)
img, out, words, seconds, mem, mb = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], int(sys.argv[4]), sys.argv[5], int(sys.argv[6])
out.mkdir(parents=True, exist_ok=True); disk = out / "disk.img"; disk.write_bytes(b""); os.truncate(disk, mb << 20)
subprocess.run([base / "usr/lib64/ld-linux-x86-64.so.2", "--library-path", base / "usr/lib64", base / "usr/bin/mkfs.btrfs", "-q", "-f", "-m", "single", "-d", "single", disk], check=True)
kernel, = (base / "usr/lib/modules").glob("*/vmlinuz"); root = S / "lost/qemu/root"
libs = ":".join(os.path.join(b, d) for b, ds, _ in os.walk(root) for d in ds if d == "x86_64-linux-gnu" and "lib" in b)
env = {**os.environ, "LD_LIBRARY_PATH": libs, "QEMU_MODULE_DIR": str(next(root.rglob("accel-tcg-x86_64.so")).parent)}
with open(out / "console.txt", "wb") as f:
    subprocess.run([root / "usr/bin/qemu-system-x86_64", "-L", root / "usr/share/seabios", "-L", root / "usr/share/qemu", "-M", "q35", "-accel", "tcg,thread=multi", "-cpu", "max", "-smp", "2", "-m", mem, "-display", "none", "-serial", "stdio", "-monitor", "none", "-no-reboot", "-net", "none",
      "-drive", f"file={img},if=virtio,format=raw,cache=unsafe,snapshot=on" + (",throttling.iops-total=" + os.environ["IOPS"] if "IOPS" in os.environ else ""), "-drive", f"file={disk},if=virtio,format=raw,cache=unsafe,discard=unmap" + (",throttling.iops-total=" + os.environ["IOPS"] if "IOPS" in os.environ else ""), "-kernel", kernel,
      "-append", f"root=/dev/vda rw console=ttyS0 loglevel=5 panic=-1 init=/usr/lib/systemd/systemd systemd.unit=test.target systemd.show_status=0 {words}"], stdin=subprocess.DEVNULL, stdout=f, stderr=subprocess.STDOUT, env=env, timeout=seconds)
disk.unlink()
