import sys, time, datetime as dt
which=sys.argv[1]; e_bits=int(sys.argv[2]); keybits=int(sys.argv[3])
sys.path.insert(0, "/tmp/wt-tpm/src" if which=="new" else "/tmp/tpm-review/old/src")
from tgos.tpm import ekcert
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
D=serialization.Encoding.DER
NOW=dt.datetime.now(dt.timezone.utc)
def nm(c): return x509.Name([x509.NameAttribute(x509.oid.NameOID.COMMON_NAME,c)])
base=rsa.generate_private_key(65537,keybits)
n=base.public_key().public_numbers().n
e=(1<<(e_bits-1))+1 if e_bits>17 else 65537
pub=rsa.RSAPublicNumbers(e,n).public_key()
signer=rsa.generate_private_key(65537,2048)
def mk(sub,pk,iss,sk,ca):
    return (x509.CertificateBuilder().subject_name(nm(sub)).issuer_name(nm(iss)).public_key(pk).serial_number(x509.random_serial_number())
      .not_valid_before(NOW-dt.timedelta(days=1)).not_valid_after(NOW+dt.timedelta(days=9)).add_extension(x509.BasicConstraints(ca=ca,path_length=None),critical=True).sign(sk,hashes.SHA256()))
cas=[mk("X",pub,"X",signer,True) for _ in range(16)]
# distinct serials -> distinct certs, same slow key
leaf=mk("leaf",rsa.generate_private_key(65537,2048).public_key(),"X",signer,False)
import struct
from tgos.tpm import structures as s
nn=signer.public_key().public_numbers().n.to_bytes(256,"big")
area=struct.pack(">HHI",s.ALG_RSA,s.ALG_SHA256,0x300B2)+struct.pack(">H",32)+bytes(32)+struct.pack(">HHHH",s.ALG_AES,128,s.ALG_CFB,s.ALG_NULL)+struct.pack(">HI",2048,0)+struct.pack(">H",256)+nn
ek=s.parse_public(area)
t=time.perf_counter()
r=ekcert.validate_ek_certificate(leaf.public_bytes(D),ek,ekcert.TrustStore(),extra_intermediates=[c.public_bytes(D) for c in cas])
print(which,"e_bits",e_bits,"keybits",keybits,"seconds %.3f"%(time.perf_counter()-t),"ignored",sum("ignored" in w for w in r.warnings))
