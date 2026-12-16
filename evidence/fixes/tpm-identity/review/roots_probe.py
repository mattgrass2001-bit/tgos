import sys, glob, collections
sys.path.insert(0, "/tmp/wt-tpm/src")
from tgos.tpm import ekcert
from cryptography.hazmat.primitives.asymmetric import rsa, ec, dsa
from cryptography import x509
import os
files=[f for f in glob.glob("/tmp/wt-tpm/data/tpm-roots/**/*",recursive=True) if os.path.isfile(f) and f.lower().endswith((".pem",".crt",".cer",".der"))]
print("files",len(files))
tot=0;rsak=collections.Counter();other=collections.Counter();fail=0;slow=0;kinds=collections.Counter()
for f in files:
    d=open(f,"rb").read()
    certs=[]
    try:
        if b"BEGIN CERT" in d: certs=ekcert.load_pem_certificates(d)
        else: certs=[ekcert._load_path_certificate(d)]
    except Exception as e:
        fail+=1; kinds["failload"]+=1; continue
    for c in certs:
        tot+=1
        try: pk=c.public_key()
        except Exception as e: kinds["pk-raises "+type(e).__name__]+=1; continue
        if isinstance(pk,rsa.RSAPublicKey):
            n=pk.public_numbers(); rsak[(n.e,pk.key_size)]+=1
            if ekcert._slow_key(c): slow+=1
        elif isinstance(pk,ec.EllipticCurvePublicKey): other["ec "+pk.curve.name]+=1
        else: other[type(pk).__name__]+=1
print("certs",tot,"loadfail files",fail,"rsa",sum(rsak.values()),rsak,"slow",slow,other,kinds)
