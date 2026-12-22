import sys, subprocess, pathlib, collections, time, tempfile
sys.path[:0]=["/tmp/review-e268/work/src","/tmp/review-e268/work/tests"]
import test_initramfs_contents as t
ir=t.ir
def arch(filler, pad):
    ents=[(n,m,d) for n,(m,d) in sorted(t.good_tree().items())]+[("zfill",0o100644,b"\0"*filler)]
    return t.newc(ents, pad)
base=len(arch(0,4))
res=collections.Counter()
p=pathlib.Path("/tmp/review-e268/z.img")
for block in (1,2,4):
    for delta in (-512,-256,-4,0,4):
        want=block*131072+delta
        a=arch(want-base,512)
        z=subprocess.run(["zstd","-qc"],input=a,capture_output=True,check=True).stdout
        p.write_bytes(z)
        for i in range(40):
            try: ir.read(p); res[(block,delta,"ok")]+=1
            except Exception as e: res[(block,delta,str(e))]+=1
for k,v in sorted(res.items()): print(k,v)
# dracut-like: much padding after the trailer
a=arch(0,4)+b"\0"*(1<<20)
p.write_bytes(subprocess.run(["zstd","-qc"],input=a,capture_output=True,check=True).stdout)
try: ir.read(p); print("1MiB padding ok")
except Exception as e: print("1MiB padding:",e)
# corrupt stream error message
z=bytearray(subprocess.run(["zstd","-qc"],input=arch(300000,512),capture_output=True,check=True).stdout)
p.write_bytes(bytes(z[:len(z)//2]))
try: ir.read(p)
except Exception as e: print("truncated:",type(e).__name__,e)
