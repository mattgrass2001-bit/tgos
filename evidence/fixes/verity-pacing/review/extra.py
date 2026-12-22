import subprocess,sys
from pathlib import Path
P=Path("pf/image/files/usr/libexec/tgos/tgos-verity-migrate")
F=[("pacing-off message dropped",'f"; pacing turned off: syncfs failed ({counts[\'pacing_off\']})"','""'),
("gap also blocks own-bytes path","        now, mine = self.clock(), self.written()\n","        now, mine = self.clock(), self.written()\n        if self.last is not None and now - self.last < PACE_GAP:\n            return\n"),
("errno lost","(ctypes.get_errno() or errno.EIO)","errno.EBADF"),
("use_errno off","use_errno=True","use_errno=False"),
("base reset only for own-bytes","        self.base = self.written()\n","        self.base = self.written() if mine is not None and self.base is not None and mine - self.base >= PACE_BYTES else self.base\n")]
o=P.read_text()
for n,a,b in F:
    assert o.count(a)==1,n
    P.write_text(o.replace(a,b))
    r=subprocess.run("cd pf && PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -q -x -p no:cacheprovider tests/test_verity_migrate.py",shell=True,capture_output=True,text=True)
    print(n,"CAUGHT" if r.returncode else "MISSED"); P.write_text(o)
