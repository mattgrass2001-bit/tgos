"""Review A: which TPM commands `tgos status` sends (tpminfo + ekroca), with a fake Infineon chip that stores an RSA EK
certificate at 0x01C00002. Records each command code, tag and handles."""
import sys, struct, datetime as dt
sys.path.insert(0, "/tmp/review-A/src")
from tgos.status import tpminfo, ekroca
from cryptography import x509
from cryptography.x509.oid import NameOID
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa

k = rsa.generate_private_key(65537, 2048)
n = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "x")])
now = dt.datetime.now(dt.timezone.utc)
cert = x509.CertificateBuilder().subject_name(n).issuer_name(n).public_key(k.public_key()).serial_number(1) \
    .not_valid_before(now).not_valid_after(now + dt.timedelta(days=1)).sign(k, hashes.SHA256()).public_bytes(serialization.Encoding.DER)
NAMES = {0x17A: "GetCapability", 0x169: "NV_ReadPublic", 0x14E: "NV_Read"}
sent = []
def send(cmd):
    tag, size, cc = struct.unpack_from(">HII", cmd)
    sent.append((NAMES.get(cc, hex(cc)), hex(tag), cmd[10:18].hex()))
    if cc == 0x17A:
        cap, prop, count = struct.unpack_from(">III", cmd, 10)
        vals = {0x105: int.from_bytes(b"IFX\0", "big"), 0x106: int.from_bytes(b"SLB9", "big"), 0x10B: 0x00070055, 0x10C: 0, 0x12C: 1024}
        props = [(p, vals.get(p, 0)) for p in range(prop, prop + count) if p in vals or 0x105 <= p <= 0x10C]
        body = struct.pack(">BII", 0, 6, len(props)) + b"".join(struct.pack(">II", p, v) for p, v in props)
        return struct.pack(">HII", 0x8001, 10 + len(body), 0) + body
    if cc == 0x169:
        attrs = (1 << 18) | (1 << 25) | (1 << 29) | (1 << 17)
        pub = struct.pack(">IHIH", 0x01C00002, 0x000B, attrs, 0) + struct.pack(">H", len(cert))
        body = struct.pack(">H", len(pub)) + pub + struct.pack(">H", 0)
        return struct.pack(">HII", 0x8001, 10 + len(body), 0) + body
    if cc == 0x14E:
        size, off = struct.unpack_from(">HH", cmd, len(cmd) - 4)
        chunk = cert[off:off + size]
        params = struct.pack(">H", len(chunk)) + chunk
        body = struct.pack(">I", len(params)) + params + bytes.fromhex("0000010000")
        return struct.pack(">HII", 0x8002, 10 + len(body), 0) + body
    raise AssertionError(cc)
info = tpminfo.read_linux("none", send=send, cpu=("GenuineIntel", 6, 151))
for line in tpminfo.text_lines(info):
    print(line[:160])
print("commands sent:")
for c in sent:
    print("  ", c)
