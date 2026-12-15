import sys,random,collections,io,contextlib
sys.path.insert(0,'./tests')
import fuzzing as F
with contextlib.redirect_stdout(io.StringIO()): lv=F.LiveVerifier()
orig=F._bound_parts_changed; c=collections.Counter()
def spy(h,s):
    r=orig(h,s); c['met_reached',r]+=1; return r
F._bound_parts_changed=spy
orig_post=lv.post
st=collections.Counter()
rng=random.Random("tgos-fuzz-http")
for i in range(150):
    with contextlib.redirect_stdout(io.StringIO()): F.t_http(lv,rng)
print(c)
# targeted: how often does a bound-part change reach 200 at all?
rng=random.Random(5); res=collections.Counter()
import json,base64,copy
for i in range(120):
    sid,h=lv.honest_evidence(); s=copy.deepcopy(h)
    w=rng.choice((("quote","message"),("quote","signature"),("ima_log",)))
    holder=s["quote"] if w[0]=="quote" else s
    holder[w[-1]]=base64.b64encode(F.mutate(rng,base64.b64decode(holder[w[-1]]))).decode()
    with contextlib.redirect_stdout(io.StringIO()): code,out=lv.post(f"/v1/sessions/{sid}/evidence",json.dumps(s).encode())
    res[w[-1],code, json.loads(out)["result"]["verdicts"]["eac_linux_v2_platform_requirements"]["state"] if code==200 else out[:60]]+=1
for k,v in sorted(res.items(),key=str): print(k,v)
