#!/usr/bin/env python3
"""Independent check: who signed every kernel module of an image, read from the appended PKCS#7 itself (my own DER reader, not
modinfo), and - with --verify - whether the signature is valid for that signer's certificate (openssl cms -verify over the
module without its signature).

usage: modsig.py MODDIR OUT.tsv [--verify CN=CERT.pem ...]
  MODDIR  /usr/lib/modules/<kver> of a mounted image.  Each --verify pairs an issuer CN with the certificate to check it against.
OUT.tsv: path, issuer CN, serial (hex), digest OID, signature OID, signature bytes, verify result (or '-')."""
import concurrent.futures
import gzip
import lzma
import os
import struct
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

from compression import zstd

MAGIC = b"~Module signature appended~\n"
OIDS = {"2.16.840.1.101.3.4.2.1": "sha256", "2.16.840.1.101.3.4.2.2": "sha384", "2.16.840.1.101.3.4.2.3": "sha512",
        "1.2.840.113549.1.1.1": "rsaEncryption", "1.2.840.113549.1.1.11": "sha256WithRSA", "1.2.840.113549.1.1.13": "sha512WithRSA",
        "2.16.840.1.101.3.4.3.17": "ML-DSA-44", "2.16.840.1.101.3.4.3.18": "ML-DSA-65", "2.16.840.1.101.3.4.3.19": "ML-DSA-87",
        "1.2.840.10045.4.3.2": "ecdsa-sha256", "1.2.840.10045.4.3.4": "ecdsa-sha512"}


def tlv(b: bytes, i: int):
    tag = b[i]
    n = b[i + 1]
    j = i + 2
    if n & 0x80:
        k = n & 0x7F
        n = int.from_bytes(b[j:j + k], "big")
        j += k
    return tag, j, n                     # content is b[j:j+n]


def kids(b: bytes, j: int, n: int):
    out, i = [], j
    while i < j + n:
        tag, cj, cn = tlv(b, i)
        out.append((tag, cj, cn))
        i = cj + cn
    return out


def oid(b: bytes) -> str:
    vals, v = [], 0
    for x in b:
        v = (v << 7) | (x & 0x7F)
        if not x & 0x80:
            vals.append(v)
            v = 0
    first = 0 if vals[0] < 40 else 1 if vals[0] < 80 else 2
    return ".".join(map(str, [first, vals[0] - 40 * first] + vals[1:]))


def cn_of(b: bytes, j: int, n: int) -> str:
    for _set, sj, sn in kids(b, j, n):
        for _seq, qj, qn in kids(b, sj, sn):
            (t1, oj, on), (t2, vj, vn) = kids(b, qj, qn)[:2]
            if b[oj:oj + on] == b"\x55\x04\x03":
                return b[vj:vj + vn].decode("utf-8", "replace")
    return "?"


def signer(p7: bytes):
    _t, j, n = tlv(p7, 0)                                    # ContentInfo
    (_o, oj, on), (_c0, cj, cn) = kids(p7, j, n)[:2]
    _t, sj, sn = tlv(p7, cj)                                 # SignedData
    sd = kids(p7, sj, sn)
    si_set = sd[-1]
    si = kids(p7, si_set[1], si_set[2])
    if len(si) != 1:
        return ("several signers", "", "", "")
    f = kids(p7, si[0][1], si[0][2])                         # SignerInfo
    sid = f[1]
    if sid[0] == 0x30:
        name, serial = kids(p7, sid[1], sid[2])[:2]
        who, ser = cn_of(p7, name[1], name[2]), p7[serial[1]:serial[1] + serial[2]].hex().upper().lstrip("0")
    else:
        who, ser = "subjectKeyIdentifier", p7[sid[1]:sid[1] + sid[2]].hex()
    dig = kids(p7, f[2][1], f[2][2])[0]
    k = 4 if f[3][0] == 0xA0 else 3                          # skip signedAttrs if present
    sig_alg = kids(p7, f[k][1], f[k][2])[0]
    d, s = oid(p7[dig[1]:dig[1] + dig[2]]), oid(p7[sig_alg[1]:sig_alg[1] + sig_alg[2]])
    return who, ser, OIDS.get(d, d) + (" +signedAttrs" if k == 4 else ""), OIDS.get(s, s)


def load(p: Path) -> bytes:
    data = p.read_bytes()
    if p.name.endswith(".xz"):
        return lzma.decompress(data)
    if p.name.endswith(".zst"):
        return zstd.decompress(data)
    if p.name.endswith(".gz"):
        return gzip.decompress(data)
    return data


def one(p: Path, root: Path, certs: dict[str, str], verify: bool):
    rel = str(p.relative_to(root))
    data = load(p)
    if not data.endswith(MAGIC):
        return (rel, "UNSIGNED", "", "", "", "0", "-")
    ms = data[-len(MAGIC) - 12:-len(MAGIC)]
    id_type, sig_len = ms[2], struct.unpack(">I", ms[8:12])[0]
    end = len(data) - len(MAGIC) - 12
    p7, body = data[end - sig_len:end], data[:end - sig_len]
    if id_type != 2:
        return (rel, f"id_type {id_type}", "", "", "", str(sig_len), "-")
    who, ser, dig, alg = signer(p7)
    res = "-"
    if verify:
        cert = certs.get(who)
        if cert is None:
            res = "NO CERT GIVEN FOR THIS SIGNER"
        else:
            with tempfile.NamedTemporaryFile(dir="/dev/shm", suffix=".p7") as fs, \
                 tempfile.NamedTemporaryFile(dir="/dev/shm", suffix=".bin") as fb:
                fs.write(p7); fs.flush(); fb.write(body); fb.flush()
                r = subprocess.run(["openssl", "cms", "-verify", "-binary", "-inform", "DER", "-in", fs.name, "-content", fb.name,
                                    "-certfile", cert, "-nointern", "-noverify", "-out", "/dev/null"], capture_output=True, text=True)
                res = "OK" if r.returncode == 0 else "FAIL: " + (r.stderr.strip().splitlines() or ["?"])[-1][:120]
    return (rel, who, ser, dig, alg, str(sig_len), res)


def main() -> None:
    root, out = Path(sys.argv[1]), Path(sys.argv[2])
    certs, verify = {}, "--verify" in sys.argv
    for a in sys.argv[3:]:
        if "=" in a:
            k, v = a.split("=", 1)
            certs[k] = v
    files = sorted(q for q in root.rglob("*") if q.is_file() and not q.is_symlink()
                   and q.name.endswith((".ko", ".ko.xz", ".ko.zst", ".ko.gz")))
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(12, os.cpu_count() or 4)) as ex:
        rows = list(ex.map(lambda q: one(q, root, certs, verify), files))
    out.write_text("".join("\t".join(r) + "\n" for r in rows))
    print(f"{root}: {len(rows)} module files")
    for (who, ser, dig, alg), c in sorted(Counter((r[1], r[2], r[3], r[4]) for r in rows).items(), key=lambda kv: -kv[1]):
        print(f"  {c:5d}  signer {who!r}  serial {ser}  digest {dig}  signature {alg}")
    if verify:
        for (who, res), c in sorted(Counter((r[1], r[6] if r[6] in ('OK', '-') else r[6][:60]) for r in rows).items()):
            print(f"  verify: {c:5d}  {who!r}: {res}")
    extra = [r for r in rows if r[0].startswith(("extra/", "updates/"))]
    print(f"  extra/ or updates/: {len(extra)} files; signers: {dict(Counter(r[1] for r in extra))}")
    intree = [r for r in rows if not r[0].startswith(("extra/", "updates/"))]
    print(f"  in-tree (kernel/ and others): {len(intree)} files; signers: {dict(Counter(r[1] for r in intree))}")


main()
