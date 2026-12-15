"""Before/after check for the EK certificate fixes of the 2026-12-15 audit (EK-1 to EK-5, record: ekcert.md).

Runs `validate_ek_certificate` of whichever `tgos` it imports over every stored chain and vector, so the same script runs
against the old and the new src/tgos/tpm/ekcert.py and the two outputs can be compared line by line:

1. Vectors: every tests/vectors/*/ek-rsa-cert.der (the swtpm EK certificates of the lab VMs) with its ek.pub, under the
   lab swtpm CA (tests/vectors/lab-swtpm-ca-root.pem, -issuer.pem) as a virtual anchor, as tests/test_ek_and_credential.py
   does.
2. The trust set data/tpm-roots, loaded as `tgos verifier --trust-physical-dir ... --physical-intermediates-dir ...`
   loads it: how many anchors and intermediates are usable, and what is skipped.
3. Copied paths. No real EK certificate is stored (each one identifies a chip), and nobody but the vendor holds a CA
   key. So for every stored intermediate the script copies its whole path with throw-away keys: each copy keeps the
   exact TBS bytes of the real certificate (names, validity, extensions with their critical flags, encodings, a
   non-strict signature algorithm encoding) and only its public key and signature differ; each anchor keeps its subject
   and validity. Under each copied intermediate it issues one certificate with the TCG EK profile and runs
   validate_ek_certificate over the copied trust set, laid out and loaded like data/tpm-roots (index.json pins the
   copies of the non-strict intermediates). So every check that reads certificate fields (validity, BasicConstraints,
   pathLenConstraint, keyUsage, critical extensions) meets the real values.

Usage, from the repository's root (the argument is the `src` directory whose tgos is checked; default src):
    python3 evidence/audit-2026-12-15/fixes/ekcert_chain_check.py [SRC]
Throw-away keys only; the output names no key, prints no certificate and no path outside the repository.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import struct
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else REPO / "src"))
sys.dont_write_bytecode = True

from cryptography import x509  # noqa: E402
from cryptography.hazmat.primitives import hashes, serialization  # noqa: E402
from cryptography.hazmat.primitives.asymmetric import ec, padding, rsa  # noqa: E402
from cryptography.x509.oid import NameOID  # noqa: E402

from tgos.tpm import ekcert  # noqa: E402
from tgos.tpm import structures as s  # noqa: E402

ROOTS = REPO / "data" / "tpm-roots"
VEC = REPO / "tests" / "vectors"
NOW = dt.datetime.now(dt.timezone.utc)
ECDSA_SHA256 = bytes.fromhex("300a06082a8648ce3d040302")
ECDSA_SHA256_NULL = bytes.fromhex("300c06082a8648ce3d0403020500")
HASHES = {"1.2.840.10045.4.3.2": hashes.SHA256, "1.2.840.10045.4.3.3": hashes.SHA384,
          "1.2.840.10045.4.3.4": hashes.SHA512, "1.2.840.113549.1.1.11": hashes.SHA256,
          "1.2.840.113549.1.1.12": hashes.SHA384, "1.2.840.113549.1.1.13": hashes.SHA512,
          "1.2.840.113549.1.1.5": hashes.SHA1, "1.2.840.10045.4.1": hashes.SHA1}


# --- DER, independent of the code under test ---------------------------------------------------------------------------
def tlv(buf: bytes, pos: int) -> tuple[int, int, int]:
    """(tag, content start, element end)."""
    n = buf[pos + 1]
    if n < 0x80:
        return buf[pos], pos + 2, pos + 2 + n
    k = n & 0x7F
    start = pos + 2 + k
    return buf[pos], start, start + int.from_bytes(buf[pos + 2:start], "big")


def children(buf: bytes, start: int, end: int) -> list[tuple[int, int, int, int]]:
    """(tag, element start, content start, element end) of each element in buf[start:end]."""
    out, pos = [], start
    while pos < end:
        tag, cs, nxt = tlv(buf, pos)
        out.append((tag, pos, cs, nxt))
        pos = nxt
    return out


def enc(tag: int, content: bytes) -> bytes:
    n = len(content)
    if n < 0x80:
        return bytes([tag, n]) + content
    b = n.to_bytes((n.bit_length() + 7) // 8, "big")
    return bytes([tag, 0x80 | len(b)]) + b + content


def oid_text(raw: bytes) -> str:
    vals, v = [], 0
    for b in raw:
        v = (v << 7) | (b & 0x7F)
        if not b & 0x80:
            vals.append(v)
            v = 0
    first = vals[0]
    return ".".join(map(str, ([0, first] if first < 40 else [1, first - 40] if first < 80 else [2, first - 80])
                         + vals[1:]))


class Cert:
    """One stored certificate, split by hand (strict parsers refuse some of them)."""

    def __init__(self, der: bytes, rel: str):
        self.der, self.rel = der, rel
        _, c0, cend = tlv(der, 0)
        parts = children(der, c0, cend)
        _, t_el, _, t_end = parts[0]
        self.tbs = der[t_el:t_end]
        self.sig_oid = oid_text(der[children(der, parts[1][2], parts[1][3])[0][2]:
                                    children(der, parts[1][2], parts[1][3])[0][3]])
        self.signature = der[parts[2][2] + 1:parts[2][3]]
        self.fields = children(self.tbs, tlv(self.tbs, 0)[1], len(self.tbs))      # offsets inside self.tbs
        f = self.fields[1:] if self.fields[0][0] == 0xA0 else self.fields
        self.sigalg_i = self.fields.index(f[1])
        self.issuer, self.subject = self.tbs[f[2][1]:f[2][3]], self.tbs[f[4][1]:f[4][3]]
        self.spki_i = self.fields.index(f[5])
        self.spki = self.tbs[f[5][1]:f[5][3]]
        self.key = serialization.load_der_public_key(self.spki)
        try:
            parsed = x509.load_der_x509_certificate(der)
            self.strict, self.names = True, (parsed.issuer, parsed.subject)
        except ValueError:
            self.strict, self.names = False, (None, None)

    def named_by(self, parent: Cert) -> bool:
        """Does this certificate name `parent` as its issuer? Byte-equal, or equal as names (string types may differ, as
        TrustAnchor.issues allows)."""
        return self.issuer == parent.subject or (self.names[0] is not None and self.names[0] == parent.names[1])

    def signed_by(self, key) -> bool:
        h = HASHES.get(self.sig_oid)
        try:
            if isinstance(key, ec.EllipticCurvePublicKey) and h:
                key.verify(self.signature, self.tbs, ec.ECDSA(h()))
            elif isinstance(key, rsa.RSAPublicKey) and h:
                key.verify(self.signature, self.tbs, padding.PKCS1v15(), h())
            elif isinstance(key, rsa.RSAPublicKey) and self.sig_oid == "1.2.840.113549.1.1.10":
                for hh in (hashes.SHA256, hashes.SHA384, hashes.SHA512):
                    try:
                        key.verify(self.signature, self.tbs, padding.PSS(padding.MGF1(hh()), hh.digest_size), hh())
                        return True
                    except Exception:  # noqa: BLE001
                        continue
                return False
            else:
                return False
            return True
        except Exception:  # noqa: BLE001
            return False

    def copy(self, public_key, signer, null_params: bool) -> bytes:
        """This certificate's TBS with `public_key` in place of its key, signed by `signer` (ecdsa-with-SHA256)."""
        alg = ECDSA_SHA256_NULL if null_params else ECDSA_SHA256
        spki = public_key.public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
        content = b"".join(alg if i == self.sigalg_i else spki if i == self.spki_i else self.tbs[el:end]
                           for i, (_, el, _, end) in enumerate(self.fields))
        tbs = enc(0x30, content)
        return enc(0x30, tbs + alg + enc(0x03, b"\x00" + signer.sign(tbs, ec.ECDSA(hashes.SHA256()))))


def extensions(c: Cert) -> list[tuple[str, bool, bytes]]:
    """(OID, critical, value) of each extension of `c`, read with this script's own DER reader."""
    out = []
    for tag, _el, cs, end in c.fields:
        if tag != 0xA3:
            continue
        _, s2, e2 = tlv(c.tbs, cs)
        for _, _xel, xs, xe in children(c.tbs, s2, e2):
            items = children(c.tbs, xs, xe)
            critical = len(items) == 3 and c.tbs[items[1][2]] != 0
            out.append((oid_text(c.tbs[items[0][2]:items[0][3]]), critical, c.tbs[items[-1][2]:items[-1][3]]))
    return out


def oid_sizes(buf: bytes, start: int, end: int) -> list[tuple[int, int]]:
    """(content bytes, longest sub-identifier in bytes) of every OBJECT IDENTIFIER in buf[start:end], also inside OCTET
    STRING and BIT STRING values that hold DER (extension values, keys). ValueError if buf[start:end] is not DER."""
    out, pos = [], start
    while pos < end:
        if pos + 2 > end or buf[pos + 1] in (0x80, 0x85, 0x86, 0x87, 0x88):
            raise ValueError("not DER")
        tag, cs, nxt = tlv(buf, pos)
        if nxt > end:
            raise ValueError("not DER")
        pos = nxt
        if tag == 0x06:
            run = longest = 0
            for b in buf[cs:nxt]:
                run += 1
                longest = max(longest, run)
                run = run if b & 0x80 else 0
            out.append((nxt - cs, longest))
        elif tag & 0x20:
            out += oid_sizes(buf, cs, nxt)
        elif tag in (0x03, 0x04):
            try:
                out += oid_sizes(buf, cs + (tag == 0x03), nxt)
            except (IndexError, ValueError):
                pass                                      # not DER inside (a signature, a key's raw bytes)
    return out


def with_issuer(c: Cert, issuer: bytes) -> Cert:
    """`c` with `issuer` (a DER Name) as its issuer; unsigned until Cert.copy() signs it."""
    f = c.fields[1:] if c.fields[0][0] == 0xA0 else c.fields
    i = c.fields.index(f[2])
    tbs = enc(0x30, b"".join(issuer if j == i else c.tbs[el:end] for j, (_, el, _, end) in enumerate(c.fields)))
    return Cert(enc(0x30, tbs + ECDSA_SHA256 + enc(0x03, b"\x00")), c.rel)


def certs_in(path: Path) -> list[bytes]:
    data = path.read_bytes()
    if b"-----BEGIN" not in data:
        return [data]
    return [c.public_bytes(serialization.Encoding.DER) for c in x509.load_pem_x509_certificates(data)]


def load_real(kind: str) -> list[Cert]:
    out = []
    for p in sorted((ROOTS / kind).glob("**/*")):
        if p.is_file() and p.suffix.lower() in (".pem", ".crt", ".cer", ".der"):
            out += [Cert(d, p.relative_to(ROOTS).as_posix()) for d in certs_in(p)]
    return out


def ek_public_area(key: rsa.RSAPrivateKey) -> bytes:
    """TPM2B_PUBLIC of an RSA-2048 EK with the TCG default template's attributes (as tests/test_ima_seal.py builds it)."""
    def tpm2b(b: bytes) -> bytes:
        return struct.pack(">H", len(b)) + b
    attrs = (s.OA_FIXED_TPM | s.OA_FIXED_PARENT | s.OA_SENSITIVE_DATA_ORIGIN | s.OA_ADMIN_WITH_POLICY | s.OA_RESTRICTED
             | s.OA_DECRYPT)
    policy = bytes.fromhex("837197674484B3F81A90CC8D46A5D724FD52D76E06520B64F2A1DA1B331469AA")
    body = (struct.pack(">HHI", s.ALG_RSA, s.ALG_SHA256, attrs) + tpm2b(policy)
            + struct.pack(">HHH", s.ALG_AES, 128, s.ALG_CFB) + struct.pack(">H", s.ALG_NULL)
            + struct.pack(">HI", 2048, 0) + tpm2b(key.public_key().public_numbers().n.to_bytes(256, "big")))
    return tpm2b(body)


def store_like_the_verifier(roots: Path) -> ekcert.TrustStore:
    st = ekcert.TrustStore()
    st.add_dir(roots / "physical", "physical")
    st.add_dir(roots / "intermediates", "physical", as_intermediate=True)
    st.verify_lenient()
    return st


def short(problems: list[str]) -> str:
    return " | ".join(problems) if problems else "-"


# --- 1. vectors ---------------------------------------------------------------------------------------------------------
def vectors() -> None:
    print("## 1. Vectors: swtpm EK certificates under the lab swtpm CA (virtual anchor)")
    st = ekcert.TrustStore()
    st.add_file(VEC / "lab-swtpm-ca-root.pem", "virtual", "lab-root")
    st.add_file(VEC / "lab-swtpm-ca-issuer.pem", "virtual", as_intermediate=True)
    for d in sorted(VEC.glob("*/ek-rsa-cert.der")):
        ek = s.parse_public((d.parent / "ek.pub").read_bytes())
        r = ekcert.validate_ek_certificate(d.read_bytes(), ek, st)
        print(f"{d.parent.name}: ok={r.ok} trust={r.trust} model={r.model} chain={len(r.chain)} "
              f"problems={short(r.problems)} warnings={short(r.warnings)}")


# --- 2. the trust set as the verifier loads it --------------------------------------------------------------------------
def trust_set() -> None:
    print("\n## 2. data/tpm-roots as the verifier loads it")
    st = store_like_the_verifier(ROOTS)
    print(f"anchors={len(st.anchors)} (lenient {sum(a.lenient for a in st.anchors)}) strict intermediates="
          f"{len(st.intermediates)} usable pinned non-strict intermediates={len(st.usable_lenient())}")
    for li in st.usable_lenient():
        print(f"  usable non-strict: {li.label}")
    for x in st.skipped:
        print(f"  skipped: {x.replace(str(REPO), '<repo>')}")


# --- 3. copied paths ----------------------------------------------------------------------------------------------------
def copied_paths() -> None:
    print("\n## 3. Copied paths: an EK certificate under the copy of every stored intermediate")
    anchors, inters = load_real("physical"), load_real("intermediates")
    index = {e["file"]: e for e in json.loads((ROOTS / "index.json").read_text())["files"]}
    everyone = anchors + inters
    shadow: dict[bytes, ec.EllipticCurvePrivateKey] = {}

    def key_of(spki: bytes):
        return shadow.setdefault(spki, ec.generate_private_key(ec.SECP256R1()))

    issuer_spki: dict[str, bytes | None] = {}
    for c in inters:
        parent = next((p for p in everyone if c.named_by(p) and c.signed_by(p.key)), None)
        issuer_spki[c.rel] = parent.spki if parent else None
    ek_key = rsa.generate_private_key(65537, 2048)
    ek = s.parse_public(ek_public_area(ek_key))
    with tempfile.TemporaryDirectory() as tmp:
        roots = Path(tmp) / "tpm-roots"
        files = []
        for c in anchors:
            out = roots / c.rel
            out.parent.mkdir(parents=True, exist_ok=True)
            own = key_of(c.spki)
            out.write_bytes(c.copy(own.public_key(), own, null_params=not c.strict))
        copies = {}
        for c in inters:
            out = roots / c.rel
            out.parent.mkdir(parents=True, exist_ok=True)
            signer = key_of(issuer_spki[c.rel]) if issuer_spki[c.rel] else ec.generate_private_key(ec.SECP256R1())
            der = c.copy(key_of(c.spki).public_key(), signer, null_params=not c.strict)
            out.write_bytes(der)
            copies[c.rel] = der
            if index.get(c.rel, {}).get("lenient") is True:
                files.append({"file": c.rel, "kind": "intermediates", "lenient": True,
                              "sha256": hashlib.sha256(der).hexdigest()})
        (roots / "index.json").write_text(json.dumps({"format": "tgos-tpm-roots/1", "files": files}))
        st = store_like_the_verifier(roots)
        print(f"copied trust set: anchors={len(st.anchors)} strict intermediates={len(st.intermediates)} usable "
              f"non-strict={len(st.usable_lenient())} skipped={len(st.skipped)}")
        for x in st.skipped:
            print(f"  skipped: {x.replace(str(roots), '<copy>')}")
        tally = {}
        for c in inters:
            leaf = (x509.CertificateBuilder().subject_name(x509.Name([]))
                    .issuer_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "placeholder")]))
                    .public_key(ek_key.public_key()).serial_number(1)
                    .not_valid_before(NOW - dt.timedelta(days=1)).not_valid_after(NOW + dt.timedelta(days=3650))
                    .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
                    .add_extension(x509.KeyUsage(False, False, True, False, False, False, False, False, False),
                                   critical=True)
                    .add_extension(x509.ExtendedKeyUsage([x509.ObjectIdentifier("2.23.133.8.1")]), critical=False)
                    .add_extension(x509.SubjectAlternativeName([x509.DirectoryName(x509.Name([
                        x509.NameAttribute(x509.ObjectIdentifier("2.23.133.2.1"), "id:00000000"),
                        x509.NameAttribute(x509.ObjectIdentifier("2.23.133.2.2"), "copy"),
                        x509.NameAttribute(x509.ObjectIdentifier("2.23.133.2.3"), "id:00000000")]))]), critical=True)
                    .sign(ec.generate_private_key(ec.SECP256R1()), hashes.SHA256()))
            # the EK certificate names the copied intermediate's subject as its issuer and is signed with its key
            lc = with_issuer(Cert(leaf.public_bytes(serialization.Encoding.DER), "leaf"), c.subject)
            der = lc.copy(ek_key.public_key(), key_of(c.spki), null_params=False)
            r = ekcert.validate_ek_certificate(der, ek, st)
            verdict = "ok" if r.ok else "REFUSED"
            tally[verdict] = tally.get(verdict, 0) + 1
            where = "issuer in the trust set" if issuer_spki[c.rel] else "issuer NOT in the trust set"
            print(f"{c.rel} [{'strict' if c.strict else 'non-strict'}; {where}]: {verdict} trust={r.trust} "
                  f"anchor={r.anchor or '-'} path={len(r.chain)} problems={short(r.problems)}")
        print(f"\ntotal: {len(inters)} intermediates; " + ", ".join(f"{k} {v}" for k, v in sorted(tally.items())))


# --- 4. survey -----------------------------------------------------------------------------------------------------
def survey() -> None:
    print("\n## 4. Survey of the stored certificates and the vector certificates (this script's own DER reader)")
    files = [(k, c) for k in ("physical", "intermediates") for c in load_real(k)]
    for d in sorted(VEC.glob("*/ek-rsa-cert.der")) + sorted(VEC.glob("lab-swtpm-ca-*.pem")):
        files += [("vector", Cert(x, d.relative_to(REPO).as_posix())) for x in certs_in(d)]
    critical, plain, eku_cas, outside, oids = {}, {}, [], [], []
    for kind, c in files:
        oids += oid_sizes(c.der, 0, len(c.der))
        for oid, crit, value in extensions(c):
            (critical if crit else plain)[oid] = (critical if crit else plain).get(oid, 0) + 1
            if oid == "2.5.29.37" and kind != "vector":
                eku_cas.append(f"{c.rel} ({'critical' if crit else 'not critical'}): "
                               + ", ".join(oid_text(value[cs:end]) for _, _, cs, end in children(value, 2, len(value))))
        if c.strict:
            cert = x509.load_der_x509_certificate(c.der)
            if not cert.not_valid_before_utc <= NOW <= cert.not_valid_after_utc:
                outside.append(f"{c.rel}: {cert.not_valid_before_utc:%Y-%m-%d} to {cert.not_valid_after_utc:%Y-%m-%d}")
    print(f"certificates: {len(files)} ({sum(k == 'physical' for k, _ in files)} anchors, "
          f"{sum(k == 'intermediates' for k, _ in files)} intermediates, {sum(k == 'vector' for k, _ in files)} vector)")
    print("marked critical: " + ", ".join(f"{o} x{n}" for o, n in sorted(critical.items())))
    print("not critical:    " + ", ".join(f"{o} x{n}" for o, n in sorted(plain.items())))
    print(f"strict certificates outside their validity period on {NOW:%Y-%m-%d}: {len(outside)}")
    for x in outside:
        print(f"  {x}")
    print(f"OBJECT IDENTIFIERs: {len(oids)}; the longest has {max(n for n, _ in oids)} bytes, the longest "
          f"sub-identifier {max(m for _, m in oids)} bytes")
    print(f"CA certificates with an extendedKeyUsage: {len(eku_cas)}; the purposes they name:")
    for purposes, n in sorted({e.split(": ", 1)[1]: sum(x.split(': ', 1)[1] == e.split(': ', 1)[1] for x in eku_cas)
                               for e in eku_cas}.items()):
        print(f"  {n} x {purposes}")


if __name__ == "__main__":
    print(f"# ekcert_chain_check.py over ekcert.py with SHA-256 "
          f"{hashlib.sha256(Path(ekcert.__file__).read_bytes()).hexdigest()[:16]}..., run {NOW:%Y-%m-%dT%H:%MZ}")
    vectors()
    trust_set()
    copied_paths()
    survey()
