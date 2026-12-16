import os, shutil, subprocess, sys, tempfile
from pathlib import Path
REPO=Path("/tmp/wt-fuzz2")
ST="src/tgos/tpm/structures.py"; DP="src/tgos/policy/deployment.py"; SL="src/tgos/eventlog/systemd_log.py"
F=[
("RF-a withdrawn only checked on first named entry",[(DP,"withdrawn = [e for e in named if e.withdrawn]","withdrawn = [e for e in named[:1] if e.withdrawn]")]),
("RF-b cfs compared by 16-char prefix",[(DP,"if e.cfs_sha256 == f.cfs_sha256]","if e.cfs_sha256[:16] == f.cfs_sha256[:16]]")]),
("RF-c WORD regex takes composefs-verity-suffix mode",[(DP,'WORD = re.compile(r"tgos-deployment:(composefs-verity|composefs):cfs-sha256:','WORD = re.compile(r"tgos-deployment:(composefs-verity|composefs)\\S*:cfs-sha256:')]),
("RF-d rest after leave: any order of sysinit/ready",[(DP,"if tuple(rest) != AFTER[:len(rest)]:","if not set(rest) <= set(AFTER) or len(rest) > 2:")]),
("RF-e EK exponent last byte ignored",[(ST,"pub.raw[52:56] != bytes(4)","pub.raw[52:55] != bytes(3)")]),
("RF-f EK sym_mode ignored",[(ST,"pub.sym_alg, pub.sym_bits, pub.sym_mode,","pub.sym_alg, pub.sym_bits, ALG_CFB,")]),
("RF-g reader accepts float pcr 11.0",[(SL,"if type(pcr) is not int or pcr != PCR:","if pcr != PCR:")]),
("RF-h from_dict record limit off by one",[(SL,"if len(records) > MAX_RECORDS:","if len(records) > MAX_RECORDS + 1:")]),
("RF-i from_dict accepts bool unreadable_records",[(SL,"not isinstance(n, int) or isinstance(n, bool) or","not isinstance(n, int) or")]),
("RF-j K-11 bound accepts non-first match (skip break on None digest -> continue is equiv; instead: bound search ignores incomplete)",[]),
("RF-k judge: plain check ignores digest mismatch when word is TGOS word",[(DP,"plain = r.string is not None and hashlib.sha256(r.string.encode(\"utf-8\")).hexdigest() == r.sha256","plain = r.string is not None and (r.string.startswith('tgos-deployment:') or hashlib.sha256(r.string.encode(\"utf-8\")).hexdigest() == r.sha256)")]),
("RF-l from_dict accepts error plus records",[(SL,"if error is not None and out:","if False:")]),
("RF-m from_dict accepts uppercase hex digest",[(SL,'_HEX64 = re.compile(r"[0-9a-f]{64}")','_HEX64 = re.compile(r"[0-9a-fA-F]{64}")')]),
("RF-n parse: unreadable counted wrong not matter; parse keeps 513-char word",[(SL,"0 < len(word) <= MAX_WORD else None","0 < len(word) <= MAX_WORD + 1 else None")]),
]
only=sys.argv[1:]
for name,edits in F:
    if not edits or (only and not any(name.startswith(o) for o in only)): continue
    with tempfile.TemporaryDirectory() as tmp:
        t=Path(tmp)
        for d in ("src","tools","tests","data","image"): shutil.copytree(REPO/d,t/d,symlinks=True)
        for d in ("evidence","lab","release"): os.symlink(REPO/d,t/d)
        bad=False
        for rel,old,new in edits:
            p=t/rel; x=p.read_text()
            if x.count(old)!=1: print("STALE",name,x.count(old)); bad=True; break
            p.write_text(x.replace(old,new))
        if bad: continue
        env=dict(os.environ,PYTHONPATH=str(t/"src"),PYTHONDONTWRITEBYTECODE="1")
        r=subprocess.run([sys.executable,"-m","pytest","-q","-p","no:cacheprovider","tests/test_fuzz_regression.py"],cwd=t,env=env,capture_output=True,text=True,timeout=600)
        fl=[l for l in r.stdout.splitlines() if l.startswith("FAILED")]
        # also the whole related unit tests, to see if pre-existing tests would catch what fuzz misses
        print(("CAUGHT" if r.returncode else "MISSED"),name,[l[:100] for l in fl[:2]],flush=True)
