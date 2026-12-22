import sys, subprocess, pathlib, os, shutil, time, tempfile, tracemalloc, resource
sys.path[:0]=["/tmp/review-e268/work/src","/tmp/review-e268/work/tests"]
import test_initramfs_contents as t
ir=t.ir
CPIO="/tmp/review-e268/root/usr/bin/cpio"
d=pathlib.Path(tempfile.mkdtemp(dir="/tmp/review-e268")); r=d/"r"; r.mkdir()
tree=t.good_tree(); tree.pop("bin")
for n,(m,data) in tree.items():
    p=r/n; p.parent.mkdir(parents=True,exist_ok=True)
    if m&0o170000==t.LINK: os.symlink(data.decode(),p)
    else: p.write_bytes(data); os.chmod(p,m&0o7777)
caps=[r/f"usr/lib/systemd/system/{u}.service.d/tgos-pcr-cap.conf" for u in ("emergency","rescue","dracut-emergency")]
for c in caps[1:]: c.unlink(); os.link(caps[0],c)
(r/"usr/lib/e1").write_bytes(b""); os.link(r/"usr/lib/e1",r/"usr/lib/e2")
# size: ~270 MB, ~5000 entries
(r/"usr/lib/fw").mkdir()
for i in range(4900): (r/f"usr/lib/fw/f{i}").write_bytes(os.urandom(4096) if i%2 else b"x"*4096)
(r/"usr/lib/fw/big").write_bytes(os.urandom(100<<20)); (r/"usr/lib/fw/big2").write_bytes(b"ab"*(80<<20))
subprocess.run(f"cd {r} && find . -print0 | sort -z | {CPIO} --null --reproducible -o -H newc -R 0:0 --quiet > ../main.cpio && zstd -q -f ../main.cpio -o ../main.zst",shell=True,check=True)
img=d/"img"; img.write_bytes(t.newc([("kernel",0o40755,b"")])+(d/"main.zst").read_bytes())
print("cpio bytes",(d/"main.cpio").stat().st_size,"img",img.stat().st_size)
t0=time.time(); e,parts=ir.read(img); print(len(e),parts,"%.2fs"%(time.time()-t0),"maxrss MB",resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024)
t0=time.time(); print(ir.pin_problems(e,t.MODULE),"check %.3fs"%(time.time()-t0))
shutil.rmtree(d)
