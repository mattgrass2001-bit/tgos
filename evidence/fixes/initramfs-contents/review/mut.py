import subprocess, sys, pathlib
R=pathlib.Path("/tmp/review-e268/work"); M="src/tgos/policy/initramfs.py"; B="image/build/build.sh"
F=[(M,"main conf etc not read",'("etc/systemd", "usr/lib/systemd"), "system.conf"','("usr/lib/systemd",), "system.conf"'),
(M,"run conf dir dropped",'"run/systemd/system.conf.d", "usr/local',  '"usr/local'),
(M,"conf .conf suffix filter removed",'n.endswith(".conf") and ',''),
(M,"run unit dir dropped",'"etc/systemd/system", "run/systemd/system",','"etc/systemd/system",'),
(M,"keep ignores etc/ostree and ABSENT",'name in FILES or name in ABSENT or','name in FILES or'),
(M,"_skip short read accepted",'        if not chunk:\n            raise ValueError("the archive ends in the middle of an entry")\n        n -= len(chunk)','        if not chunk:\n            return\n        n -= len(chunk)'),
(M,"zstd exit ignored","if proc.wait() != 0:","if proc.wait() and False:"),
(M,"070702 dropped",'_NEWC = (b"070701", b"070702")','_NEWC = (b"070701",)'),
(M,"wants in usr/lib only/etc", "for d in _UNIT_DIRS for n in [f", "for d in _UNIT_DIRS[::3] for n in [f"),
(M,"dir counts as program",' and entries[f"{d}/{prog}"].kind == "file"',''),
(M,"hardlink pending dropped",'                    entries[other] = Entry(lmode, b"" if keep(other) else None)','                    pass'),
(B,"gate message no exit",'  exit 1\nfi\nrm -rf /var/tmp/tgos-initramfs','  true\n  exit 1\nfi\nrm -rf /var/tmp/tgos-initramfs'),
(B,"gate path awk field",'awk \'{print $2}\'','awk \'{print $2}\''),
]
for rel,n,o,new in F:
    if o==new: continue
    p=R/rel; s=p.read_text(); assert s.count(o)==1,(n,s.count(o))
    p.write_text(s.replace(o,new))
    r=subprocess.run([sys.executable,"-m","pytest","-q","-x","-p","no:cacheprovider","tests/test_initramfs_contents.py"],cwd=R,capture_output=True,text=True,env={"PYTHONPATH":"src","PYTHONDONTWRITEBYTECODE":"1","PATH":"/usr/bin:/bin:/usr/local/bin"})
    p.write_text(s); print("caught " if r.returncode else "MISSED ",n)
