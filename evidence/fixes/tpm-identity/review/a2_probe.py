import sys, time, datetime as dt, struct
which = sys.argv[1]; kind = sys.argv[2]; mode = sys.argv[3]
sys.path.insert(0, f"/tmp/wt-tpm/src" if which=="new" else "/tmp/tpm-review/old/src")
from tgos.tpm import ekcert, structures as s
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa, ec
D=serialization.Encoding.DER
NOW=dt.datetime.now(dt.timezone.utc)
def nm(c): return x509.Name([x509.NameAttribute(x509.oid.NameOID.COMMON_NAME,c)])
def newkey():
    if kind=="rsa4096": return rsa.generate_private_key(65537,4096), hashes.SHA256()
    if kind=="p521": return ec.generate_private_key(ec.SECP521R1()), hashes.SHA512()
    if kind=="sect571": return ec.generate_private_key(ec.SECT571R1()), hashes.SHA512()
    if kind=="bp512": return ec.generate_private_key(ec.BrainpoolP512R1()), hashes.SHA512()
    if kind=="rsa2048": return rsa.generate_private_key(65537,2048), hashes.SHA256()
def mk(sub, subkey, iss, issk, h, ca=True):
    b=(x509.CertificateBuilder().subject_name(nm(sub)).issuer_name(nm(iss)).public_key(subkey.public_key())
       .serial_number(x509.random_serial_number()).not_valid_before(NOW-dt.timedelta(days=1)).not_valid_after(NOW+dt.timedelta(days=99))
       .add_extension(x509.BasicConstraints(ca=ca,path_length=None),critical=True))
    return b.sign(issk,h)
leafkey=rsa.generate_private_key(65537,2048)
n=int(sys.argv[4]) if len(sys.argv)>4 else 16
keys=[newkey() for _ in range(n)]
# all CAs named "X" (same subject), ca_i signed by ca_{i+1}
if mode=="samename":
    cas=[mk("X",keys[i][0],"X",keys[i+1][0] if i+1<n else keys[i][0],keys[i][1]) for i in range(n)]
    leaf=mk("leaf",leafkey,"X",keys[0][0],keys[0][1],ca=False)
elif mode=="dups":  # 16 byte-identical copies of one CA
    ca=mk("X",keys[0][0],"X",keys[0][0],keys[0][1]); cas=[ca]*n
    leaf=mk("leaf",leafkey,"X",keys[0][0],keys[0][1],ca=False)
elif mode=="nomatch": # 16 distinct CAs same name, none signs leaf
    cas=[mk("X",keys[i][0],"X",keys[i][0],keys[i][1]) for i in range(n)]
    leaf=mk("leaf",leafkey,"X",leafkey,hashes.SHA256(),ca=False)
count=[0]; orig=ekcert._issued_by
def counting(a,b):
    count[0]+=1; return orig(a,b)
ekcert._issued_by=counting
body=bytearray(); 
# EK area: L-1 shaped with leafkey modulus
nmod=leafkey.public_key().public_numbers().n.to_bytes(256,"big")
area=struct.pack(">HHI",s.ALG_RSA,s.ALG_SHA256,0x000300B2)+struct.pack(">H",32)+bytes.fromhex("837197674484B3F81A90CC8D46A5D724FD52D76E06520B64F2A1DA1B331469AA")+struct.pack(">HHHH",s.ALG_AES,128,s.ALG_CFB,s.ALG_NULL)+struct.pack(">HI",2048,0)+struct.pack(">H",256)+nmod
ek=s.parse_public(area)
store=ekcert.TrustStore()
t=time.perf_counter()
res=ekcert.validate_ek_certificate(leaf.public_bytes(D),ek,store,extra_intermediates=[c.public_bytes(D) for c in cas])
dt_=time.perf_counter()-t
print(which,kind,mode,"issued_by calls",count[0],"seconds %.3f"%dt_, "ignored warnings",sum('ignored' in w for w in res.warnings))
