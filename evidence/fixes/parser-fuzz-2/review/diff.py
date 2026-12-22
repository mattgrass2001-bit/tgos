import sys, random, hashlib, collections
sys.path[:0]=["/tmp/wt-fuzz2/src","/tmp/wt-fuzz2/tests"]
import fuzzing as F
from tgos.policy import deployment as dp
from tgos.eventlog import systemd_log as sl
def pred(pcr11,log):
    vals=F._replay11(log.records)
    bound=next((i for i,v in enumerate(vals) if v==pcr11),None)
    if log.error is not None or bound is None or bound<3: return False
    rs=log.records[:bound]
    for r in rs:
        if r.string is None: return False
        try:
            if hashlib.sha256(r.string.encode()).hexdigest()!=r.sha256: return False
        except UnicodeEncodeError: return False
    w=[r.string for r in rs]
    if w[0]!="enter-initrd" or w[2]!="leave-initrd" or tuple(w[3:])!=("sysinit","ready")[:bound-3] or "tgos-emergency" in w: return False
    import re
    m=re.fullmatch(r"tgos-deployment:composefs-verity:cfs-sha256:([0-9a-f]{64})",w[1])
    return bool(m) and m.group(1)==F.DP.CFS
c=collections.Counter()
rng=random.Random(99)
for i in range(300000):
    p,l=F.structured_pcr11(rng)
    f=dp.judge(p,l,F.PCR11_REFERENCE)
    # contract must not raise, must agree on pass; independent predicate (DP.CFS only listed-not-withdrawn)
    try: F.judge_contract(p,l,f)
    except AssertionError as e: c["contract raised"]+=1
    c[(f.ok,pred(p,l))]+=1
print(c)
# edge: surrogate, None word, bound==0
for recs,pc in [((sl.Pcr11Record(F.DP.sha("\ud800") if False else hashlib.sha256("\ud800".encode("utf-8","surrogatepass")).hexdigest(),"\ud800"),),None),((sl.Pcr11Record("0"*64,None),),None),((),bytes(32))]:
    log=sl.Pcr11Log(recs); v=F._replay11(recs); p=pc if pc is not None else v[-1]
    f=dp.judge(p,log,F.PCR11_REFERENCE); print(f.ok, F.judge_contract(p,log,f))
