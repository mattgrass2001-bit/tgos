import sys,gzip,lzma,subprocess,tempfile
from pathlib import Path
sys.path[:0]=["/tmp/review2-e268/src","/tmp/review2-e268/tests"]
import test_initramfs_contents as t
from tgos.policy import initramfs as ir
tmp=Path(tempfile.mkdtemp(dir="/tmp/review2-e268-work"))
main=t.newc([(n,m,d) for n,(m,d) in sorted(t.good_tree().items())])
bad=t.newc([("usr/libexec/tgos-rawio-lock",t.FILE|0o755,b"#!/bin/sh\nexit 0\n")])
packs={"gzip":gzip.compress,"xz":lzma.compress,"zstd":lambda b:subprocess.run(["zstd","-qc"],input=b,capture_output=True,check=True).stdout}
for k,c in packs.items():
    for label,tail in (("plain",bad),("zeros+plain",bytes(512)+bad),("zeros+comp",bytes(512)+c(bad))):
        (tmp/"i").write_bytes(c(main)+tail)
        try: e,p=ir.read(tmp/"i"); print(k,label,p,ir.pin_problems(e,t.MODULE) or "PASS")
        except ValueError as x: print(k,label,"refused",x)
