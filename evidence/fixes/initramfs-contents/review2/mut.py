import subprocess,sys,os
from pathlib import Path
p=Path("src/tgos/policy/initramfs.py"); o=p.read_text()
M=[('alias any dir','if d in _UNIT_DIRS and e.kind == "link":','if d == UNITS and e.kind == "link":'),
('unread dropped','    problems += unread\n','\n'),
('dir in dropin dir flagged','and entries[n].kind != "dir":',':'),
('nested conf counted',' and "/" not in n[len(d) + 1:]})','})'),
('first main only',"[p for p in _MAIN_CONF if p in entries][:1]","[p for p in _MAIN_CONF if p in entries][::-1]"),
('no hop limit->loop',"if hops > _LINK_HOPS:\n                return None","if hops > _LINK_HOPS:\n                break"),
('.. ignored','            if done:\n                done.pop()\n','            pass\n'),
('absolute link relative','if target.startswith("/"):\n                done = []','if False:\n                done = []'),
('nonzero trailing after plain',"if name == \"TRAILER!!!\":","if name.startswith(\"TRAILER\"):"),
('comment check removed','if line.lstrip()[:1] in ("#", ";"):','if False:'),
('escape count',"escaped = not escaped if c == \"\\\\\" else False","escaped = c == \"\\\\\""),
]
for n,a,b in M:
    assert o.count(a)==1,(n,o.count(a)); p.write_text(o.replace(a,b))
    try: r=subprocess.run([sys.executable,"-m","pytest","-q","-x","-p","no:cacheprovider","tests/test_initramfs_contents.py"],capture_output=True,text=True,timeout=300,env={**os.environ,"PYTHONPATH":"src","PYTHONDONTWRITEBYTECODE":"1"});print(n,"caught" if r.returncode else "MISSED")
    finally: p.write_text(o)
