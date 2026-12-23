"""python3 -I run.py REPO FOLDER PROGRAM OUT SECONDS SEED: the small VM of init.py with PROGRAM as its tgos-verity-migrate. FOLDER holds the unpacked base of 0.1.10 (base/new) and an unpacked QEMU
(lost/qemu/root). before.txt: PROGRAM from 3b7be172 (candidate 3); after.txt: PROGRAM from the repair. Both with 900 seconds and seed 2, without KVM."""
import importlib.util, os, subprocess, sys
from pathlib import Path
repo, S, program, out, seconds, seed = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), Path(sys.argv[4]), int(sys.argv[5]), sys.argv[6]
spec = importlib.util.spec_from_file_location("skv", repo / "lab/small-kernel-vm.py"); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
m.INIT = (Path(__file__).parent / "init.py").read_text()
base = S / "base/new"; out.mkdir(parents=True, exist_ok=True)
m.GUARDS = program                     # the archive's second file is the program, under the name of the other one
m.initrd(base, out / "initrd")
disk = out / "disk.img"; disk.write_bytes(b""); os.truncate(disk, 1 << 30)
subprocess.run([base / "usr/lib64/ld-linux-x86-64.so.2", "--library-path", base / "usr/lib64", base / "usr/bin/mkfs.btrfs", "-q", "-f", "-m", "single", "-d", "single", disk], check=True)
kernel, = (base / "usr/lib/modules").glob("*/vmlinuz")
root = S / "lost/qemu/root"
libs = ":".join(os.path.join(b, d) for b, ds, _ in os.walk(root) for d in ds if d == "x86_64-linux-gnu" and "lib" in b)
env = {**os.environ, "LD_LIBRARY_PATH": libs, "QEMU_MODULE_DIR": str(next(root.rglob("accel-tcg-x86_64.so")).parent)}
with open(out / "console.txt", "wb") as f:
    subprocess.run([root / "usr/bin/qemu-system-x86_64", "-L", root / "usr/share/seabios", "-L", root / "usr/share/qemu", "-M", "q35", "-accel", "tcg,thread=multi", "-cpu", "max", "-smp", "2", "-m", "1500", "-display", "none",
      "-serial", "stdio", "-monitor", "none", "-no-reboot", "-net", "none", "-drive", f"file={disk},if=virtio,format=raw,cache=unsafe,discard=unmap", "-kernel", kernel, "-initrd", out / "initrd",
      "-append", f"console=ttyS0 loglevel=7 panic=-1 stress={seconds} seed={seed}"], stdin=subprocess.DEVNULL, stdout=f, stderr=subprocess.STDOUT, env=env, timeout=seconds + 600)
