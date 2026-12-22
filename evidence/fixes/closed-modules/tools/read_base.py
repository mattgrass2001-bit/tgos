#!/usr/bin/env python3
"""Reads the kernel's module indexes, modprobe.d, modules-load.d and the names of the module files out of an image in a registry, layer by layer with digest checks (E-478).

    python3 -I read_base.py ghcr.io/ublue-os/bazzite@sha256:... FOLDER [LAYER,LAYER...]"""
import sys,tarfile,hashlib,json,re,concurrent.futures as cf,importlib.util
from pathlib import Path
R=Path(__file__).resolve().parents[4]; s=importlib.util.spec_from_file_location("bf",R/"tools/bootfiles.py"); b=importlib.util.module_from_spec(s); sys.path.insert(0,str(R/"tools")); s.loader.exec_module(b)
image,out=sys.argv[1],Path(sys.argv[2]); out.mkdir(parents=True,exist_ok=True)
host,repo,token,man,conf=b._open_image(image)
W=re.compile(r"^(usr/)?(etc|lib|usr/lib|run)/(modprobe\.d|sysctl\.d|modules-load\.d)/|^usr/etc/(modprobe\.d|sysctl\.d)/|^usr/lib/modules/[^/]+/modules\.[a-z.]+$|sysctl\.conf$")
def one(i):
    L=man["layers"][i]; z=L["mediaType"].endswith("+zstd"); h=hashlib.sha256(); names=[]; got={}
    with b._get(f"https://{host}/v2/{repo}/blobs/{L['digest']}",token) as r, b._layer_stream(r,h,z) as rd:
        with tarfile.open(fileobj=rd,mode="r|" if z else "r|*") as t:
            for m in t:
                n=m.name.removeprefix("./")
                if n.startswith("usr/lib/modules/"): names.append(n)
                if W.search(n):
                    if m.isfile(): got[n]=t.extractfile(m).read()
                    else: got[n]=("-> "+m.linkname).encode() if m.linkname else b""
        rd.drain()
    assert "sha256:"+h.hexdigest()==L["digest"]
    return i,names,got
ONLY=[int(x) for x in sys.argv[3].split(",")] if len(sys.argv)>3 else None
hist=[x for x in conf["history"] if not x.get("empty_layer")]
N=len(man["layers"]); print([(i,man["layers"][i]["size"]>>20,(x.get("created_by","")+" "+x.get("comment",""))[:90]) for i,x in enumerate(hist) if "kernel" in str(x)])
names=[]; k=sum(l["size"] for l in man["layers"]); print(N,"layers",k>>20,"MiB",flush=True)
with cf.ThreadPoolExecutor(6) as ex:
    res=sorted(ex.map(one,sorted(ONLY or range(N),key=lambda i:-man["layers"][i]["size"])))
for i,n,g in res:
    names+=n
    for p,d in g.items():
        f=out/p; f.parent.mkdir(parents=True,exist_ok=True); f.write_bytes(d)
(out/"modules.txt").write_text("\n".join(sorted(set(names)))+"\n"); print(len(names),"module names")
