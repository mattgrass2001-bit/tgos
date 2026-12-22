import sys, json, glob, base64, os
sys.path.insert(0,"/tmp/wt-tpm/src")
from tgos.tpm import structures as s
seen={}
for f in glob.glob("/tmp/wt-tpm/**/*",recursive=True):
    if not os.path.isfile(f) or os.path.getsize(f)>20_000_000: continue
    n=os.path.basename(f)
    try:
        if n in("ek.pub","ek_public","ek.pub.bin") or (n.startswith("ek") and n.endswith((".pub",".bin")) and os.path.getsize(f)<400):
            d=open(f,"rb").read(); seen[f]=("file",d)
        elif f.endswith((".json",".msg")):
            t=open(f,"r",errors="ignore").read()
            if '"ek_public"' not in t: continue
            j=json.loads(t)
            def walk(o):
                if isinstance(o,dict):
                    for k,v in o.items():
                        if k=="ek_public" and isinstance(v,str): yield base64.b64decode(v)
                        else: yield from walk(v)
                elif isinstance(o,list):
                    for v in o: yield from walk(v)
            for i,d in enumerate(walk(j)): seen[f+"#%d"%i]=("json",d)
    except Exception as e: pass
ok=bad=0
for f,(k,d) in sorted(seen.items()):
    try:
        p=s.parse_public(d); pr=s.check_endorsement_key(p)
    except Exception as e: pr=["parse "+str(e)]
    print("OK " if not pr else "BAD", f.replace("/tmp/wt-tpm/",""), (pr[0][:80] if pr else ""))
