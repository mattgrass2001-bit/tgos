"""python3 run.py FOLDER OUT SECONDS SEED. FOLDER holds the unpacked base of 0.1.10 (base/new) and an unpacked QEMU (lost/qemu/root). init.py is the first program of the VM."""
import importlib.util, os, re, subprocess, sys
from pathlib import Path
S=Path(sys.argv[1]); out=Path(sys.argv[2]); seconds=int(sys.argv[3]); seed=sys.argv[4]
spec=importlib.util.spec_from_file_location("skv",Path(__file__).resolve().parents[5]/"lab/small-kernel-vm.py"); m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
m.INIT=(Path(__file__).parent/"init.py").read_text()
base=S/"base/new"; out.mkdir(parents=True,exist_ok=True)
m.initrd(base,out/"initrd")
disk=out/"disk.img"; disk.write_bytes(b""); os.truncate(disk,6<<30)
subprocess.run([base/"usr/lib64/ld-linux-x86-64.so.2","--library-path",base/"usr/lib64",base/"usr/bin/mkfs.btrfs","-q","-f",disk],check=True)
kernel,=(base/"usr/lib/modules").glob("*/vmlinuz")
root=S/"lost/qemu/root"
libs=":".join(os.path.join(b,d) for b,ds,_ in os.walk(root) for d in ds if d=="x86_64-linux-gnu" and "lib" in b)
env={**os.environ,"LD_LIBRARY_PATH":libs,"QEMU_MODULE_DIR":str(next(root.rglob("accel-tcg-x86_64.so")).parent)}
with open(out/"console.txt","wb") as f:
    subprocess.run([root/"usr/bin/qemu-system-x86_64","-L",root/"usr/share/seabios","-L",root/"usr/share/qemu","-M","q35","-accel","tcg,thread=multi","-cpu","max","-smp","2","-m","2000","-display","none","-serial","stdio","-monitor","none","-no-reboot","-net","none",
      "-drive",f"file={disk},if=virtio,format=raw,cache=writeback,discard=unmap","-kernel",kernel,"-initrd",out/"initrd","-append",f"console=ttyS0 loglevel=7 panic=-1 hung_task_panic=0 stress={seconds} seed={seed}"],
      stdin=subprocess.DEVNULL,stdout=f,stderr=subprocess.STDOUT,env=env,timeout=seconds+300)
