import sys,random,collections,io,contextlib,json,base64,copy
sys.path.insert(0,'./tests')
import fuzzing as F
with contextlib.redirect_stdout(io.StringIO()): lv=F.LiveVerifier()
rng=random.Random(5)
raw0=lv.ima
for i in range(400):
    sid,h=lv.honest_evidence(); s=copy.deepcopy(h)
    m=F.mutate(rng,raw0)
    s["ima_log"]=base64.b64encode(m).decode()
    with contextlib.redirect_stdout(io.StringIO()): code,out=lv.post(f"/v1/sessions/{sid}/evidence",json.dumps(s).encode())
    if code==200 and json.loads(out)["result"]["verdicts"]["eac_linux_v2_platform_requirements"]["state"].startswith("met"):
        print("MET", i, len(raw0), len(m), m==raw0, m[:len(raw0)]==raw0, len(m)>len(raw0))
        print("NAME", m[12412+28:12412+34], m[8057+28:8057+34], raw0[8057+28:8057+34])
        d=[j for j in range(min(len(m),len(raw0))) if m[j]!=raw0[j]]; print("first diff",d[:5], "tail", m[len(raw0):][:60].hex() if len(m)>len(raw0) else "")
from tgos.eventlog import ima
lg=ima.parse(raw0)
off=0
for e in lg.entries:
    n=len(F._ima_entry_bytes(e))
    for p in (12441,8087):
        if off<=p<off+n: print(p,"entry",e.index,"pcr",e.pcr,e.template,"violation",e.violation,"off",off,"n",n, "rel",p-off, "hash_input[:80]",e.hash_input[:80])
    off+=n
print(collections.Counter(e.pcr for e in lg.entries), len(lg.entries))
print("orig name", raw0[8057+28:8057+34], "mut at 8087..", m[8087:8091] if False else "")
