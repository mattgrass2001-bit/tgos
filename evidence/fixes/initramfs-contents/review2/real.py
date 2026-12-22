import sys; sys.path.insert(0,"/tmp/review2-e268/src")
from pathlib import Path
from tgos.policy import initramfs as ir
import pickle
E,parts=ir.read(Path("/tmp/review2-e268-dev.img"), keep=lambda n: ir.wanted(n) or n.startswith(("usr/lib/systemd/","etc/systemd/")))
print(parts,len(E),ir.pin_problems(E,Path("image/files")/ir.MODULE))
print(ir.manager_settings(E))
dirs=ir._UNIT_DIRS+ir._CONF_DIRS
links={n:e.data.decode() for n,e in E.items() if e.kind=="link"}
print("-- dir symlinks / links affecting unit/conf paths")
for n,t in links.items():
    if any((d==n or d.startswith(n+"/")) for d in dirs) or any(n.startswith(d+"/") and n.endswith(".d") for d in dirs) or n in ("bin","sbin","lib","lib64","usr/local","usr/sbin","var/run"): print(n,"->",t)
print("-- unit dir entries in non-usr/lib")
for n in sorted(E):
    if any(n.startswith(d+"/") for d in ir._UNIT_DIRS if d!=ir.UNITS): print(n, E[n].kind, links.get(n,""))
print("-- drop-ins in usr/lib")
for n in sorted(E):
    if n.startswith(ir.UNITS+"/") and ".d/" in n: print(n)
print("-- aliases")
for n,t in links.items():
    d,_,name=n.rpartition("/")
    if d in ir._UNIT_DIRS:
        r=ir.resolve(E,n)
        if r and r.rsplit("/",1)[-1]!=name: print(n,"->",t)
for p in ["sha256sum","sleep","mkdir","cat","mv","bash","sh"]:
    print(p,[ (d,E.get(f"{d}/{p}") and E[f"{d}/{p}"].kind, links.get(f"{d}/{p}")) for d in ("usr/bin",) ])
print("dev/null", E.get("dev/null"))
print([n for n in E if "conf.d" in n and "systemd/system" in n])
