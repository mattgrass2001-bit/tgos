import sys,os,shutil,subprocess,tempfile,json
from pathlib import Path
src=open('./evidence/fixes/parser-fuzz/planted-faults.py').read().split("TEST =")[0]
ROOT=Path('.'); ns={'__file__':str(ROOT/'evidence/fixes/parser-fuzz/planted-faults.py')}
exec(src,ns); FAULTS=ns['FAULTS']
runner='''
import sys,random,collections,io,contextlib
sys.path.insert(0,'./tests')
import fuzzing as F, test_fuzz_regression as T
seed=sys.argv[1]; res={}
def run(name,n,one):
    rng=random.Random(f"{seed}-{name}")
    for i in range(n):
        try: one(rng)
        except Exception as e:
            res[name]=i; return
    res[name]=None
for name,(t,seeds) in sorted(F.BYTE_TARGETS.items()):
    pool=seeds(); run(name,T.BYTE_INPUTS[name],lambda r:t(F.mutate(r,r.choice(pool))))
run("slog",300,lambda r:F.t_eventlog(F.structured_log(r)))
run("sima",1500,lambda r:F.t_ima(F.structured_ima(r)))
run("ssig",1500,lambda r:F.t_signature_lists(F.structured_signature_lists(r)))
with contextlib.redirect_stdout(io.StringIO()): lv=F.LiveVerifier()
run("runtime",120,lambda r:F.t_runtime(lv,r))
def h(r):
    with contextlib.redirect_stdout(io.StringIO()): F.t_http(lv,r)
run("http",150,h)
import json; print(json.dumps({k:v for k,v in res.items() if v is not None}))
'''
Path('/tmp/fuzz-review/runner.py').write_text(runner)
for name,rel,edits in FAULTS[1:]:
    with tempfile.TemporaryDirectory() as tmp:
        shutil.copytree(ROOT/'src',Path(tmp)/'src'); os.symlink(ROOT/'data',Path(tmp)/'data')
        f=Path(tmp)/'src'/rel; t=f.read_text()
        for o,n in edits: t=t.replace(o,n)
        f.write_text(t)
        env=dict(os.environ,PYTHONPATH=str(Path(tmp)/'src'),PYTHONDONTWRITEBYTECODE='1')
        out=[]
        for seed in ("a","b","c","d","e"):
            r=subprocess.run([sys.executable,'/tmp/fuzz-review/runner.py',seed],cwd=ROOT,env=env,capture_output=True,text=True)
            out.append(r.stdout.strip().splitlines()[-1] if r.stdout.strip() else r.stderr[-200:])
        print(name[:40]); [print("   ",o) for o in out]
