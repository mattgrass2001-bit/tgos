"""EK certificates that are not strict DER, as three makers write them (D-465, KI-540, KI-541, KI-547, E-910, E-915):
- 13 of the 17 stored Nuvoton roots have a name that is one SET of {C, O, CN} in an order that strict DER does not allow, and a chip's
  certificate repeats its root's name as the issuer;
- Intel's certificates of the platforms before its On-Die CA write out an extension's critical flag FALSE and cA FALSE;
- AMD's certificates from the issuer TPMINTRM have no seconds in their two times.

The Nuvoton names are the real ones, byte for byte, out of data/tpm-roots/physical/nuvoton. The certificates are made here with throw-away
keys, and a test key stands in for each root's, which only the maker has. A real certificate names one PC and never comes into this
repository. Tests named test_control_* pass on the code before the change too, and so do those of a certificate with any other defect: the old code
refused them all. What each of these catches is shown by planted faults (evidence/fixes/honest-pcs/planted-faults.py).
"""
from __future__ import annotations

import dataclasses
import datetime as dt
import hashlib
import itertools
from pathlib import Path

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, padding, rsa
from cryptography.x509.oid import NameOID

import test_audit_ekcert as A
import test_ima_seal as S
from test_audit_ekcert import ek  # noqa: F401  (module fixture: an RSA EK and its public area)
from tgos.tpm import ekcert

NUVOTON = Path(__file__).resolve().parents[1] / "data" / "tpm-roots" / "physical" / "nuvoton"
DER = serialization.Encoding.DER


def _strict(der: bytes) -> bool:
    try:
        ekcert.load_certificate(der)
        return True
    except ValueError:
        return False


ROOTS = {p.stem: p.read_bytes() for p in sorted(NUVOTON.glob("*.cer"))}
OUT_OF_ORDER = [n for n, der in ROOTS.items() if not _strict(der)]
IN_ORDER = [n for n, der in ROOTS.items() if _strict(der)]
ONE = "Nuvoton_TPM_Root_CA_2110"
ROOT_NAME = ekcert.parse_lenient_intermediate(ROOTS[ONE], ONE).subject_der


def members(rdn: bytes) -> list[bytes]:
    """The elements of a SET, each whole. Written apart from the code under test."""
    out, pos = [], A._header(rdn, 0)[0]
    while pos < len(rdn):
        end = A._header(rdn, pos)[1]
        out.append(rdn[pos:end])
        pos = end
    return out


def copy_of(der: bytes) -> bytes:
    """What the code under test reads in place of `der`."""
    return ekcert._strict_copy(der)[0]


def tbs_parts(tbs: bytes) -> list[bytes]:
    return members(tbs)         # the same walk: a SEQUENCE's elements, each whole


def one_set(parts: list[bytes]) -> bytes:
    """A Name of one SET with these members, in this order."""
    return A._tlv(0x30, A._tlv(0x31, b"".join(parts)))


def signed(tbs: bytes, key, alg=hashes.SHA256()) -> bytes:
    if isinstance(key, rsa.RSAPrivateKey):                  # sha256WithRSAEncryption
        return A._tlv(0x30, tbs + bytes.fromhex("300d06092a864886f70d01010b0500") + A._tlv(0x03, b"\x00" + key.sign(tbs, padding.PKCS1v15(), alg)))
    oid = {"sha256": "300a06082a8648ce3d040302", "sha384": "300a06082a8648ce3d040303", "sha1": "300906072a8648ce3d0401"}[alg.name]
    return A._tlv(0x30, tbs + bytes.fromhex(oid) + A._tlv(0x03, b"\x00" + key.sign(tbs, ec.ECDSA(alg))))


def leaf(ek_key, issuer: bytes, signer, *, subject: bytes | None = None, alg=hashes.SHA256(), **kw) -> bytes:
    """An EK certificate with the name `issuer` (and `subject`), byte for byte, signed over exactly these bytes."""
    args = {"ca": False, "key_usage": A.EK_KU, "eku": [A.EK_EKU], "san": False, "extra": ((nuvoton_san(), True),), **kw}
    parts = tbs_parts(A.make_cert("", "stand-in", ek_key.public_key(), signer, **args).tbs_certificate_bytes)
    parts[3] = issuer                                       # version, serialNumber, signature, issuer, validity, subject
    if subject is not None:
        parts[5] = subject
    if alg.name == "sha1":
        parts[2] = bytes.fromhex("300906072a8648ce3d0401")
    return signed(A._tlv(0x30, b"".join(parts)), signer, alg)


def nuvoton_san() -> x509.SubjectAlternativeName:
    return x509.SubjectAlternativeName([x509.DirectoryName(x509.Name([
        x509.NameAttribute(x509.ObjectIdentifier("2.23.133.2.1"), "id:4E544300"),
        x509.NameAttribute(x509.ObjectIdentifier("2.23.133.2.2"), "NPCT75x"),
        x509.NameAttribute(x509.ObjectIdentifier("2.23.133.2.3"), "id:00070002")]))])


def anchored(root: str, key) -> tuple[ekcert.TrustStore, bytes]:
    """A trust store with the stored root as it is loaded, but for its key: a test key stands in. And the root's name."""
    st = ekcert.TrustStore()
    st.add_file(NUVOTON / f"{root}.cer", "physical", root)
    st.anchors = [dataclasses.replace(st.anchors[0], public_key=key.public_key())]
    return st, st.anchors[0].subject_der


def check(der: bytes, ek, store, chain=()) -> ekcert.EKCertResult:
    return ekcert.validate_ek_certificate(der, ek[1], store, extra_intermediates=list(chain))


# --- what the stored roots are ----------------------------------------------------------------------------------------
def test_control_thirteen_of_the_seventeen_stored_nuvoton_roots_are_out_of_order():
    assert (len(OUT_OF_ORDER), len(IN_ORDER)) == (13, 4)
    for name in OUT_OF_ORDER:
        with pytest.raises(ValueError, match="InvalidSetOrdering"):
            ekcert.load_certificate(ROOTS[name])


@pytest.mark.parametrize("name", OUT_OF_ORDER)
def test_the_copy_to_read_differs_from_a_real_root_only_in_the_order_inside_its_names(name):
    der = ROOTS[name]
    copy = copy_of(der)
    assert copy != der and len(copy) == len(der) and sorted(copy) == sorted(der)
    before, after = (tbs_parts(x[A._header(x, 0)[0]:A._header(x, A._header(x, 0)[0])[1]]) for x in (der, copy))
    for i, (old, new) in enumerate(zip(before, after, strict=True)):
        if i not in (3, 5):                                 # issuer, subject
            assert old == new
        else:
            (a,), (b,) = members(old), members(new)         # one SET each
            assert sorted(members(a)) == members(b) and members(a) != members(b)
    assert der[A._header(der, A._header(der, 0)[0])[1]:] == copy[A._header(copy, A._header(copy, 0)[0])[1]:]     # the signature
    assert "Nuvoton Technology Corporation" in ekcert.load_certificate(copy).subject.rfc4514_string()


# --- honest chips -----------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("name", OUT_OF_ORDER)
def test_a_chip_certificate_that_repeats_its_roots_name_is_accepted(ek, name):  # noqa: F811
    key = A.ca_key()
    store, issuer = anchored(name, key)
    der = leaf(ek[0], issuer, key)
    assert not _strict(der)
    res = check(der, ek, store)
    assert A.accepted(res), res.problems
    assert res.key_matches_ek and res.manufacturer == "Nuvoton" and res.model == "NPCT75x"
    assert any("original bytes" in w for w in res.warnings)
    assert res.chain_shown == [ekcert.EK_SHOWN, f"{name} (non-strict encoding)"]


@pytest.mark.parametrize("name", IN_ORDER)
def test_control_a_chip_under_a_root_in_order_is_accepted(ek, name):  # noqa: F811
    key = A.ca_key()
    store, issuer = anchored(name, key)
    assert A.accepted(check(leaf(ek[0], issuer, key), ek, store))


def test_a_subject_out_of_order_is_read_too(ek):  # noqa: F811
    key = A.ca_key()
    store, issuer = anchored(ONE, key)
    assert A.accepted(check(leaf(ek[0], issuer, key, subject=issuer), ek, store))


def test_a_root_with_an_rsa_key_signs_as_well(ek):  # noqa: F811
    key, other = (rsa.generate_private_key(65537, 2048) for _ in range(2))
    store, issuer = anchored(OUT_OF_ORDER[0], key)
    assert A.accepted(check(leaf(ek[0], issuer, key), ek, store))
    assert A.refused(check(leaf(ek[0], issuer, other), ek, store), "no trusted issuer found")


def test_the_whole_attestation_is_met(tmp_path):
    key, tpm = A.ca_key(), S.SimTPM(tmp_path)
    store, issuer = anchored(ONE, key)
    _, result = A._run_attestation(tmp_path, store, tpm, leaf(tpm.ek, issuer, key), [])
    assert (A._verdict(result), A._tpm1(result), result["platform"]["tpm_trust"]) == ("met", "pass", "physical")


# --- and nothing else -------------------------------------------------------------------------------------------------
def test_no_changed_byte_is_accepted(ek):  # noqa: F811
    """Every byte of the certificate, one at a time. A byte outside what is signed may only be one that the strict readers of every
    other certificate do not mind either; there is none here."""
    key = A.ca_key()
    store, issuer = anchored(ONE, key)
    der = leaf(ek[0], issuer, key)
    assert A.accepted(check(der, ek, store))
    passed = []
    for i in range(len(der)):
        bad = bytearray(der)
        bad[i] ^= 0x01
        if check(bytes(bad), ek, store).ok:
            passed.append(i)
    assert not passed


def test_another_signer_is_refused(ek):  # noqa: F811
    store, issuer = anchored(ONE, A.ca_key())
    assert A.refused(check(leaf(ek[0], issuer, A.ca_key()), ek, store), "no trusted issuer found")


def test_another_chips_certificate_is_refused(ek, tmp_path):  # noqa: F811
    key, other = A.ca_key(), S.SimTPM(tmp_path)
    store, issuer = anchored(ONE, key)
    assert A.refused(check(leaf(other.ek, issuer, key), ek, store), "does not match the TPM's endorsement key")


def test_a_set_has_no_order_so_every_order_names_the_same_root(ek):  # noqa: F811
    """X.501: the parts of one SET have no order. A chip's certificate may write them in DER's order below a root that does not (no
    TPM 2.0 certificate of Nuvoton has been seen), and in any other. The root's own key signed each of these."""
    key = A.ca_key()
    store, issuer = anchored(ONE, key)
    parts = members(members(issuer)[0])
    for order in itertools.permutations(parts):
        assert A.accepted(check(leaf(ek[0], one_set(list(order)), key), ek, store))
        assert A.refused(check(leaf(ek[0], one_set(list(order)), A.ca_key()), ek, store), "no trusted issuer found")


def test_control_another_name_under_the_roots_own_key_is_refused(ek):  # noqa: F811
    """One part missing, one twice, one changed, and the parts as three SETs: none is the root's name."""
    key = A.ca_key()
    store, issuer = anchored(ONE, key)
    a, b, c = members(members(issuer)[0])
    changed = c.replace(b"Nuvoton", b"Nuvotom") if b"Nuvoton" in c else a.replace(b"Nuvoton", b"Nuvotom")
    others = [one_set([a, b]), one_set([a, b, c, c]), one_set([changed, b, c]), one_set([]),
              A._tlv(0x30, b"".join(A._tlv(0x31, p) for p in (a, b, c))), A._tlv(0x30, A._tlv(0x30, a + b + c)), issuer + issuer]
    for name in others:
        assert not check(leaf(ek[0], name, key), ek, store).ok


def test_a_signature_over_the_copy_in_order_proves_nothing(ek):  # noqa: F811
    """A certificate that was signed in order, with its names put out of order afterward: the bytes are not what was signed."""
    key = A.ca_key()
    store, issuer = anchored(ONE, key)
    in_order = one_set(sorted(members(members(issuer)[0])))
    genuine = leaf(ek[0], in_order, key)
    assert _strict(genuine)
    moved = genuine.replace(in_order, issuer)
    assert moved != genuine and not _strict(moved)
    assert A.refused(check(moved, ek, store), "no trusted issuer found")


def test_control_the_copy_in_order_of_an_accepted_certificate_is_refused(ek):  # noqa: F811
    key = A.ca_key()
    store, issuer = anchored(ONE, key)
    copy = leaf(ek[0], issuer, key).replace(issuer, one_set(sorted(members(members(issuer)[0]))))
    assert _strict(copy) and A.refused(check(copy, ek, store), "no trusted issuer found")


def test_a_ca_that_the_tpm_sends_counts_only_under_a_stored_root(ek):  # noqa: F811
    """The rules for a CA on the way are those of every certificate: strict itself, and signed by a stored root."""
    root_key, inter_key = A.ca_key(), A.ca_key()
    rootc = A.make_cert("Vendor Root", "Vendor Root", root_key.public_key(), root_key, ca=True, key_usage=A.CA_KU)
    name = x509.Name([x509.RelativeDistinguishedName([x509.NameAttribute(NameOID.COMMON_NAME, "Issuing CA"),
                                                      x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Vendor")])])
    now = dt.datetime.now(dt.timezone.utc)

    def inter(signer) -> bytes:
        return (x509.CertificateBuilder().subject_name(name).issuer_name(rootc.subject).public_key(inter_key.public_key())
                .serial_number(5).not_valid_before(now - dt.timedelta(days=1)).not_valid_after(now + dt.timedelta(days=99))
                .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True).sign(signer, hashes.SHA256())
                .public_bytes(DER))

    store = ekcert.TrustStore([ekcert.TrustAnchor(rootc.subject.public_bytes(), root_key.public_key(), "physical", "root", "root")])
    der = leaf(ek[0], one_set(members(members(name.public_bytes())[0])[::-1]), inter_key)
    assert not _strict(der) and A.accepted(check(der, ek, store, [inter(root_key)]))
    assert A.refused(check(der, ek, store), "no trusted issuer found")
    assert A.refused(check(der, ek, store, [inter(A.ca_key())]), "no trusted issuer found")
    assert A.refused(check(leaf(ek[0], one_set(members(members(name.public_bytes())[0])[::-1]), A.ca_key()), ek, store,
                           [inter(root_key)]), "no trusted issuer found")
    another = one_set(members(members(name.public_bytes().replace(b"Issuing CA", b"Issuing CB"))[0])[::-1])
    assert A.refused(check(leaf(ek[0], another, inter_key), ek, store, [inter(root_key)]), "no trusted issuer found"), "the CA's key alone is not enough"
    # A CA with this name and a kind of key that the library does not know signed nothing, and the search goes on.
    good = tbs_parts(ekcert.parse_lenient_intermediate(inter(root_key), "x").tbs)
    odd = signed(A._tlv(0x30, b"".join(p.replace(bytes.fromhex("06072a8648ce3d0201"), bytes.fromhex("06072a8648ce3d0209")) for p in good)), root_key)
    with pytest.raises(Exception, match="1.2.840.10045.2.9|key type|Unknown"):
        ekcert.load_certificate(odd).public_key()
    assert A.accepted(check(der, ek, store, [odd, inter(root_key)]))
    assert A.refused(check(der, ek, store, [odd]), "no trusted issuer found")


def test_a_name_that_cannot_be_read_is_no_other_name():
    """The walk compares the issuer's name with each stored one, and goes on."""
    odd = b"\x30\x81\x03\x31\x01\x00"                                    # a length that is not in the shortest form
    assert not ekcert._same_name(odd, odd[:-1] + b"\x01") and not ekcert._same_name(ROOT_NAME, bytes(len(ROOT_NAME))) and ekcert._same_name(odd, odd)


def test_a_name_that_the_library_cannot_read_is_no_certificate(ek):  # noqa: F811
    """As for a strict certificate (audit EK-4): the copy's names are read at once, not on the way through the chain."""
    key = A.ca_key()
    store, issuer = anchored(ONE, key)
    problems = check(leaf(ek[0], issuer, key, subject=one_set([A._tlv(0x30, bytes.fromhex("0603550403") + A._tlv(0x0C, b"\xff\xfe"))])), ek, store).problems
    assert len(problems) == 1 and problems[0].startswith("EK certificate is not valid DER X.509: "), problems


@pytest.mark.parametrize("what, why", [
    ({"ca": True, "key_usage": A.CA_KU}, "is a CA certificate"),
    ({"eku": [x509.ObjectIdentifier("1.3.6.1.5.5.7.3.2")]}, "lacks tcg-kp-EKCertificate"),
    ({"extra": ((nuvoton_san(), True), (x509.UnrecognizedExtension(x509.ObjectIdentifier("1.2.3.4"), b"\x05\x00"), True))},
     "unknown critical extension 1.2.3.4")], ids=["a CA", "another purpose", "an unknown critical extension"])
def test_the_other_rules_hold_as_for_every_certificate(ek, what, why):  # noqa: F811
    key = A.ca_key()
    store, issuer = anchored(ONE, key)
    assert A.refused(check(leaf(ek[0], issuer, key, **what), ek, store), why)


def test_control_a_second_defect_is_refused_with_the_strict_readers_words(ek):  # noqa: F811
    key = A.ca_key()
    store, issuer = anchored(ONE, key)
    tbs = tbs_parts(ekcert.parse_lenient_intermediate(leaf(ek[0], issuer, key), "x").tbs)
    tbs[2] = bytes.fromhex("300c06082a8648ce3d0403020500")                  # NULL parameters after ecdsa-with-SHA256
    der = signed(A._tlv(0x30, b"".join(tbs)), key)
    assert A.refused(check(der, ek, store), "not valid DER X.509")


@pytest.mark.parametrize("der", ["3000", "30023000", "300430020500", "30", "", "0500", "3003020105", "3006300430003000"])
def test_control_what_is_no_certificate_gets_the_strict_readers_words_alone(ek, der):  # noqa: F811
    with pytest.raises(ValueError) as strict:
        ekcert.load_certificate(bytes.fromhex(der))
    problem, = check(bytes.fromhex(der), ek, vendor()[0]).problems
    assert problem == f"EK certificate is not valid DER X.509: {strict.value}"


def test_a_second_reason_is_named_beside_the_strict_readers(ek):  # noqa: F811
    """SHA-1, and two algorithms: one in what is signed, another beside the signature."""
    key = A.ca_key()
    store, issuer = anchored(ONE, key)
    for alg, inside in ((hashes.SHA1(), "1.2.840.10045.4.1"), (hashes.SHA384(), "1.2.840.10045.4.3.2")):
        res = check(leaf(ek[0], issuer, key, alg=alg), ek, store)
        assert A.refused(res, "not valid DER X.509", "without the defects that TGOS allows", f"(inside the signed part {inside}) is not supported"), res.problems


def test_the_key_usage_that_a_strict_certificate_may_have_is_read_here_too(ek):  # noqa: F811
    """KI-91: some makers count the unused bits wrongly (03 02 06 20). With the defects of this file and without them, it is the same key usage."""
    key = A.ca_key()
    store, issuer = anchored(ONE, key)
    in_order = one_set(sorted(members(members(issuer)[0])))
    for name, usage in itertools.product((in_order, issuer), ("03020520", "03020620", "03020106")):
        parts = tbs_parts(ekcert.parse_lenient_intermediate(leaf(ek[0], name, key), "x", leaf=True).tbs)
        old = bytes.fromhex("0404") + bytes.fromhex("03020520")
        assert parts[-1].count(old) == 1
        parts[-1] = parts[-1].replace(old, bytes.fromhex("0404" + usage))
        res = check(signed(A._tlv(0x30, b"".join(parts)), key), ek, store)
        assert A.accepted(res) if usage != "03020106" else A.refused(res, "keyCertSign"), (usage, res.problems)


def test_a_long_name_is_not_read_for_every_stored_certificate(ek, monkeypatch):  # noqa: F811
    """A PC sends the name, and the store has hundreds of others: one longer than any maker's is not read, and any other one once."""
    store = ekcert.TrustStore()
    store.add_dir(NUVOTON.parent, "physical")
    assert len(store.anchors) > 40 and max(len(a.subject_der) for a in store.anchors) * 4 < ekcert.NAME_MAX_BYTES
    calls, real = [], ekcert._elements
    monkeypatch.setattr(ekcert, "_elements", lambda buf: calls.append(buf) or real(buf))
    for members_, times in ((999, 0), (50, 1)):
        name = one_set([A._tlv(0x30, bytes.fromhex("0603550403") + A._tlv(0x0C, f"{i:04}".encode())) for i in range(members_)])
        assert (len(name) > ekcert.NAME_MAX_BYTES) is (times == 0)
        calls.clear()
        assert not any(ekcert._same_name(a.subject_der, name) for a in store.anchors)
        assert calls.count(name) == times, "as often as the name is read"
        assert A.refused(check(leaf(ek[0], name, A.ca_key()), ek, store), "no trusted issuer found")


def text(value: str, tag: int) -> bytes:
    return A._tlv(tag, value.encode({0x1E: "utf-16-be", 0x1C: "utf-32-be"}.get(tag, "utf-8")))


def named(*parts: tuple[str, int], one: bool = False) -> bytes:
    """A Name with these texts as its common name, organization and unit: a SET for each, or one for all."""
    attrs = [A._tlv(0x30, bytes.fromhex(oid) + text(*p)) for oid, p in zip(("0603550403", "060355040a", "060355040b"), parts, strict=False)]
    return one_set(sorted(attrs)) if one else A._tlv(0x30, b"".join(A._tlv(0x31, a) for a in attrs))


TYPES = {"UTF8String": 0x0C, "PrintableString": 0x13, "BMPString": 0x1E, "UniversalString": 0x1C}


def an_issuing_ca(name: bytes, key, root_key, root: bytes) -> bytes:
    parts = tbs_parts(A.make_cert("CA", "Root", key.public_key(), root_key, ca=True, key_usage=A.CA_KU).tbs_certificate_bytes)
    parts[3], parts[5] = root, name
    return signed(A._tlv(0x30, b"".join(parts)), root_key)


@pytest.mark.parametrize("one", [False, True])
@pytest.mark.parametrize("kind", TYPES)
@pytest.mark.parametrize("strict", [True, False])
def test_the_text_type_of_the_issuers_name_does_not_count(ek, kind, one, strict):  # noqa: F811
    """RFC 5280, 7.1. Eight of the stored issuing CAs write their root's name in another type than the root. The key decides."""
    root_key, key, other = A.ca_key(), A.ca_key(), A.ca_key()
    mine, theirs = (named(("Issuing CA 1", t), ("Vendor", 0x0C), ("TPM", t), one=one) for t in (0x0C, TYPES[kind]))
    root = A._name("Vendor Root").public_bytes()
    store = ekcert.TrustStore([ekcert.TrustAnchor(root, root_key.public_key(), "physical", "root", "root")])
    ca = an_issuing_ca(mine, key, root_key, root)
    assert _strict(ca)

    def one_leaf(name: bytes, signer) -> bytes:
        parts = tbs_parts(ekcert.parse_lenient_intermediate(leaf(ek[0], name, signer) if strict else intel(ek[0], signer), "x", leaf=True).tbs)
        parts[3] = name
        der = signed(A._tlv(0x30, b"".join(parts)), signer)
        assert _strict(der) is strict
        return der
    assert A.accepted(check(one_leaf(theirs, key), ek, store, [ca]))
    assert A.refused(check(one_leaf(theirs, other), ek, store, [ca]), "no trusted issuer found")
    assert A.refused(check(one_leaf(theirs, key), ek, store), "no trusted issuer found")
    another = named(("Issuing CA 2", TYPES[kind]), ("Vendor", 0x0C), ("TPM", TYPES[kind]), one=one)
    assert A.refused(check(one_leaf(another, key), ek, store, [ca]), "no trusted issuer found"), "the CA's key alone is not enough"
    straight = ekcert.TrustStore([ekcert.TrustAnchor(mine, key.public_key(), "physical", "root", "root")])
    assert A.accepted(check(one_leaf(theirs, key), ek, straight)) and A.refused(check(one_leaf(another, key), ek, straight), "no trusted issuer found")


def test_a_certificate_that_names_two_algorithms_stays_refused_whatever_its_names_text_type(ek):  # noqa: F811
    """The library refuses it below a CA; so does the check that stands in for the library's where only the text type differs."""
    root_key, key = A.ca_key(), A.ca_key()
    root = A._name("Vendor Root").public_bytes()
    store = ekcert.TrustStore([ekcert.TrustAnchor(root, root_key.public_key(), "physical", "root", "root")])
    ca = an_issuing_ca(named(("CA", 0x0C)), key, root_key, root)
    for kind in (0x0C, 0x13):
        parts = tbs_parts(ekcert.load_certificate(leaf(ek[0], named(("CA", kind)), key)).tbs_certificate_bytes)
        assert A.accepted(check(signed(A._tlv(0x30, b"".join(parts)), key), ek, store, [ca]))
        parts[2] = bytes.fromhex("300a06082a8648ce3d040303")                # inside: SHA-384, and the signature is one over SHA-256
        assert A.refused(check(signed(A._tlv(0x30, b"".join(parts)), key), ek, store, [ca]), "no trusted issuer found"), kind


RSA_WITH = {"md5": "2a864886f70d010104", "sha1": "2a864886f70d010105", "sha224": "2a864886f70d01010e", "sha256": "2a864886f70d01010b", "sha384": "2a864886f70d01010c"}
EC_WITH = {"sha1": "2a8648ce3d0401", "sha224": "2a8648ce3d040301", "sha256": "2a8648ce3d040302", "sha384": "2a8648ce3d040303"}
HASHES = {"md5": hashes.MD5, "sha1": hashes.SHA1, "sha224": hashes.SHA224, "sha256": hashes.SHA256, "sha384": hashes.SHA384}


@pytest.fixture(scope="module")
def rsa_ca():
    return rsa.generate_private_key(65537, 2048)


HASH_OIDS = {"md5": "2a864886f70d0205", "sha1": "2b0e03021a", "sha224": "608648016503040204", "sha256": "608648016503040201", "sha384": "608648016503040202"}


def rsa_signature(key, data: bytes, hash_name: str) -> bytes:
    """The signature of PKCS #1 v1.5, calculated here: Fedora's OpenSSL, which TGOS has too, refuses to sign with SHA-1 and an RSA key, and somebody else's need not."""
    info = A._tlv(0x30, A._tlv(0x30, A._tlv(0x06, bytes.fromhex(HASH_OIDS[hash_name])) + b"\x05\0") + A._tlv(0x04, hashlib.new(hash_name, data, usedforsecurity=False).digest()))
    numbers, size = key.private_numbers(), key.key_size // 8
    return pow(int.from_bytes(b"\0\1" + b"\xff" * (size - 3 - len(info)) + b"\0" + info), numbers.d, numbers.public_numbers.n).to_bytes(size)


@pytest.mark.parametrize("name", ["sha224", "sha256", "sha384"])
def test_control_the_signature_calculated_here_is_the_librarys(rsa_ca, name):  # noqa: F811
    assert rsa_signature(rsa_ca, b"x", name) == rsa_ca.sign(b"x", padding.PKCS1v15(), HASHES[name]())


@pytest.mark.parametrize("kind", ["rsa", "ec"])
def test_which_signatures_count_below_a_ca_does_not_depend_on_the_names_text_type(ek, rsa_ca, kind):  # noqa: F811
    """Whoever writes a certificate picks the text type. So a broken hash, or an algorithm that is not the key's, must not pass with one type and fail with
    another: the library decides, for each."""
    root_key, key = A.ca_key(), rsa_ca if kind == "rsa" else A.ca_key()
    root = A._name("Vendor Root").public_bytes()
    store = ekcert.TrustStore([ekcert.TrustAnchor(root, root_key.public_key(), "physical", "root", "root")])
    ca = an_issuing_ca(named(("CA", 0x0C)), key, root_key, root)
    child = ekcert.load_certificate(leaf(ek[0], named(("CA", 0x13)), key))
    assert ekcert._issued_by(child, ekcert.load_certificate(ca))
    assert not ekcert._issued_by(child, ekcert.load_certificate(an_issuing_ca(named(("CB", 0x0C)), key, root_key, root))), "the key alone is not enough"
    passed = set()
    for (names_kind, table), (hash_name, hash_) in itertools.product((("rsa", RSA_WITH), ("ec", EC_WITH)), HASHES.items()):
        if hash_name not in table:
            continue
        algorithm = A._tlv(0x30, A._tlv(0x06, bytes.fromhex(table[hash_name])) + (b"\x05\0" if names_kind == "rsa" else b""))
        answers = {}
        for text_type in (0x0C, 0x13, 0x1E):
            parts = tbs_parts(ekcert.load_certificate(leaf(ek[0], named(("CA", text_type)), A.ca_key())).tbs_certificate_bytes)
            parts[2] = algorithm
            tbs = A._tlv(0x30, b"".join(parts))
            signature = rsa_signature(key, tbs, hash_name) if kind == "rsa" else key.sign(tbs, ec.ECDSA(hash_()))
            answers[text_type] = check(A._tlv(0x30, tbs + algorithm + A._tlv(0x03, b"\0" + signature)), ek, store, [ca]).ok
        assert len(set(answers.values())) == 1, (names_kind, hash_name, answers)
        passed |= {(names_kind, hash_name)} if answers[0x0C] else set()
    assert passed == {(kind, h) for h in ("sha224", "sha256", "sha384")}


X = A._tlv(0x30, bytes.fromhex("0603550403") + A._tlv(0x0C, b"x"))               # CN=x


@pytest.mark.parametrize("a, b, same", [
    (one_set([X]), one_set([X, X]), False), (one_set([X]), one_set([X.replace(bytes.fromhex("0603550403"), bytes.fromhex("060355040a"))]), False),
    (named(("x", 0x0C)), named(("x", 0x1E)), True), (named(("x", 0x0C)), named(("X", 0x0C)), False), (named(("x", 0x0C)), named(("x ", 0x13)), False),
    (named(("a", 0x0C), ("b", 0x0C)), named(("a", 0x0C)), False), (named(("a", 0x0C), ("b", 0x0C)), named(("a", 0x0C), ("b", 0x0C), one=True), False),
    (one_set([A._tlv(0x30, bytes.fromhex("0603550403") + A._tlv(0x03, b"\x00x"))]), one_set([A._tlv(0x30, bytes.fromhex("0603550403") + A._tlv(0x0C, b"\x00x"))]), False),
    (one_set([A._tlv(0x30, bytes.fromhex("0603550403") + A._tlv(0x0C, b"\xff"))]), one_set([A._tlv(0x30, bytes.fromhex("0603550403") + A._tlv(0x13, b"\xff"))]), False),
    (one_set([A._tlv(0x30, bytes.fromhex("0603550403"))]), one_set([A._tlv(0x30, bytes.fromhex("060355040a"))]), False)])
def test_which_names_are_the_same(a, b, same):
    """The same characters under the same attributes in the same parts; what is no text is itself only."""
    assert ekcert._same_name(a, b) is same and ekcert._same_name(b, a) is same and ekcert._same_name(a, a)


@pytest.mark.parametrize("form", ["a name", "Intel", "AMD"])
def test_below_a_stored_ca_that_is_not_strict_itself(ek, tmp_path, form):  # noqa: F811
    """data/tpm-roots has such CAs, each pinned by its SHA-256 (D-039). Both sides are read from their original bytes then."""
    store, key, cn_text = A.lenient_trust_set(tmp_path)
    cn = A._name(cn_text).public_bytes()

    def one(signer, issuer=cn) -> bytes:
        der = {"Intel": intel, "AMD": amd}[form](ek[0], signer) if form != "a name" else leaf(ek[0], issuer, signer, subject=one_set(
            [A._tlv(0x30, bytes.fromhex("0603550403") + A._tlv(0x0C, t)) for t in (b"two", b"one")]))
        parts = tbs_parts(ekcert.parse_lenient_intermediate(der, "x", leaf=True).tbs)
        parts[3] = issuer
        return signed(A._tlv(0x30, b"".join(parts)), signer)
    assert not _strict(one(key))
    res = check(one(key), ek, store)
    assert A.accepted(res) and any("lenient" in c for c in res.chain_shown), (res.problems, res.chain_shown)
    assert A.refused(check(one(A.ca_key()), ek, store), "no trusted issuer found")
    assert cn == named((cn_text, 0x0C)) and A.accepted(check(one(key, named((cn_text, 0x13))), ek, store))
    assert A.refused(check(one(key, A._name("Pinned Lenient CB").public_bytes()), ek, store), "no trusted issuer found")


def test_which_key_a_certificate_is_for(ek, tmp_path):  # noqa: F811
    """What the agent asks before it keeps one (D-468). Who signed it is the verifier's question."""
    key, other = A.ca_key(), S._public_area(S.SimTPM(tmp_path).ek, True)
    mine = S._public_area(ek[0], True)
    for der in (leaf(ek[0], ROOT_NAME, key), intel(ek[0], key), amd(ek[0], key)):
        assert not _strict(der) and ekcert.certifies(der, mine) and not ekcert.certifies(der, other)
        assert not ekcert.certifies(der[:-1], mine) and not ekcert.certifies(der, mine[:-1])


def test_a_revoked_one_is_refused(ek):  # noqa: F811
    """By the name as it stands in the certificate, and by the name as a revocation list in strict DER would write it."""
    key = A.ca_key()
    store, issuer = anchored(ONE, key)
    der = leaf(ek[0], issuer, key)
    copy = ekcert.load_certificate(copy_of(der))
    entry = {"issuer": "Nuvoton", "date": "2026-12-24", "reason": "keyCompromise", "crl": "test"}
    for name in [issuer, copy.issuer.public_bytes()] + [one_set(list(o)) for o in itertools.permutations(members(members(issuer)[0]))]:
        for text in (copy.issuer.rfc4514_string(), "the same name in another order"):
            store.revocations = ekcert.Revocations(by_serial={copy.serial_number: [(key.public_key(), (name, text), entry)]})
            assert A.refused(check(der, ek, store), "was revoked by its issuer Nuvoton")
    other_type = issuer.replace(b"\x13", b"\x0c", 1)                    # the same text, as another string type
    assert other_type != issuer
    store.revocations = ekcert.Revocations(by_serial={copy.serial_number: [(key.public_key(), (other_type, copy.issuer.rfc4514_string()), entry)]})
    assert A.refused(check(der, ek, store), "was revoked by its issuer Nuvoton")
    store.revocations = ekcert.Revocations(by_serial={copy.serial_number: [(key.public_key(), (one_set([]), "another CA with this key"), entry)]})
    assert A.accepted(check(der, ek, store))


# --- a critical flag FALSE that is written out (Intel, KI-541) --------------------------------------------------------
FALSE, NOTE = b"\x01\x01\x00", x509.ObjectIdentifier("1.2.3.4")
NAME = {"ca": False, "key_usage": A.EK_KU, "eku": [A.EK_EKU], "san": False,
        "extra": ((nuvoton_san(), True), (x509.UnrecognizedExtension(NOTE, b"\x05\x00"), False))}


def intel(ek_key, key, *, edit=lambda exts: exts, **kw) -> bytes:
    """An EK certificate as Intel writes them: 01 01 00 in each extension that is not critical, and cA FALSE in basicConstraints.
    `edit` changes the extensions, one (OID, flag bytes, value element) each, before the certificate is signed."""
    parts = tbs_parts(A.make_cert("", "Vendor Root", ek_key.public_key(), key, **{**NAME, **kw}).tbs_certificate_bytes)
    exts = []
    for ext in members(members(parts[-1])[0]):
        oid, *flag, value = members(ext)
        if oid == bytes.fromhex("0603551d13"):              # basicConstraints
            value = A._tlv(0x04, bytes.fromhex("3003010100"))
        exts.append((oid, flag[0] if flag else FALSE, value))
    parts[-1] = A._tlv(0xA3, A._tlv(0x30, b"".join(A._tlv(0x30, b"".join(e)) for e in edit(exts))))
    return signed(A._tlv(0x30, b"".join(parts)), key)


def vendor() -> tuple[ekcert.TrustStore, ec.EllipticCurvePrivateKey]:
    key = A.ca_key()
    root = A.make_cert("Vendor Root", "Vendor Root", key.public_key(), key, ca=True, key_usage=A.CA_KU)
    return ekcert.TrustStore([ekcert.TrustAnchor(root.subject.public_bytes(), key.public_key(), "physical", "root", "root")]), key


def test_an_intel_certificate_is_accepted(ek):  # noqa: F811
    store, key = vendor()
    der = intel(ek[0], key)
    with pytest.raises(ValueError, match="EncodedDefault.*Extension::critical"):
        ekcert.load_certificate(der)
    res = check(der, ek, store)
    assert A.accepted(res) and res.model == "NPCT75x", res.problems
    assert any("critical flag FALSE is written out" in w and "original bytes" in w for w in res.warnings)
    copy = copy_of(der)
    assert len(der) - len(copy) == 3 * der.count(FALSE + b"\x04") > 0 and FALSE + b"\x04" not in copy


def test_no_changed_byte_of_an_intel_certificate_is_accepted(ek):  # noqa: F811
    store, key = vendor()
    der = intel(ek[0], key)
    assert A.accepted(check(der, ek, store))
    assert not [i for i in range(len(der)) for x in (0x01, 0xFF) if check(der[:i] + bytes([der[i] ^ x]) + der[i + 1:], ek, store).ok]


def test_the_copy_of_an_intel_certificate_is_not_what_was_signed(ek):  # noqa: F811
    store, key = vendor()
    der = intel(ek[0], key)
    assert _strict(copy_of(der)) and A.refused(check(copy_of(der), ek, store), "no trusted issuer found")
    assert A.refused(check(intel(ek[0], A.ca_key()), ek, store), "no trusted issuer found")


def flags(new: bytes, oid: bytes = b"\x06\x03\x2a\x03\x04"):
    """The flag of the extension 1.2.3.4 as `new`."""
    return lambda exts: [(o, new if o == oid else f, v) for o, f, v in exts]


@pytest.mark.parametrize("flag, why", [
    (b"\x01\x01\xff", "unknown critical extension 1.2.3.4"),               # TRUE: never dropped
    (b"\x01\x01\x01", "not valid DER X.509"),                              # neither of DER's two values
    (b"\x01\x02\x00\x00", "not valid DER X.509"), (b"\x01\x81\x01\x00", "not valid DER X.509"),
    (b"\x02\x01\x00", "not valid DER X.509"), (FALSE + FALSE, "not valid DER X.509")],
    ids=["TRUE", "01", "two bytes", "a long length", "an INTEGER", "twice"])
def test_only_the_false_that_der_leaves_out_is_left_out(ek, flag, why):  # noqa: F811
    store, key = vendor()
    assert A.refused(check(intel(ek[0], key, edit=flags(flag)), ek, store), why)


@pytest.mark.parametrize("what, why", [
    ({"ca": True, "key_usage": A.CA_KU}, "keyCertSign"), ({"eku": [x509.ObjectIdentifier("1.3.6.1.5.5.7.3.2")]}, "lacks tcg-kp-EKCertificate")],
    ids=["a CA's key usage", "another purpose"])
def test_the_other_rules_hold_for_an_intel_certificate_too(ek, what, why):  # noqa: F811
    store, key = vendor()
    assert A.refused(check(intel(ek[0], key, **what), ek, store), why)


def test_an_extension_twice_is_refused_also_with_two_flags(ek):  # noqa: F811
    store, key = vendor()
    for flag in (FALSE, b"\x01\x01\xff", b""):
        assert A.refused(check(intel(ek[0], key, edit=lambda exts: exts + [(exts[-1][0], flag, exts[-1][2])]), ek, store))


def test_a_length_that_is_not_in_ders_shortest_form_is_refused(ek):  # noqa: F811
    """The copy is written with DER's lengths, so another form must not get lost on the way."""
    store, key = vendor()
    parts = tbs_parts(ekcert.parse_lenient_intermediate(intel(ek[0], key), "x").tbs)
    tbs = b"".join(parts)
    for bad in (b"\x30\x83" + len(tbs).to_bytes(3, "big") + tbs,                                            # the tbsCertificate
                A._tlv(0x30, b"".join(parts[:-1]) + b"\xa3\x83" + (len(parts[-1]) - 4).to_bytes(3, "big") + parts[-1][4:])):
        der = signed(bad, key)
        assert not check(der, ek, store).ok


# --- times without seconds (AMD, KI-547) ------------------------------------------------------------------------------
BEFORE, AFTER = b"1606071212Z", b"3606071212Z"


def amd(ek_key, key, times=(BEFORE, AFTER), tags=(0x17, 0x17), **kw) -> bytes:
    """An EK certificate with these two times, byte for byte, signed over exactly these bytes."""
    parts = tbs_parts(A.make_cert("", "Vendor Root", ek_key.public_key(), key, **{**NAME, **kw}).tbs_certificate_bytes)
    parts[4] = A._tlv(0x30, b"".join(A._tlv(tag, t) for tag, t in zip(tags, times, strict=True)))
    return signed(A._tlv(0x30, b"".join(parts)), key)


def test_an_amd_certificate_is_accepted_and_its_times_are_the_full_minutes(ek):  # noqa: F811
    store, key = vendor()
    der = amd(ek[0], key)
    with pytest.raises(ValueError, match="Validity::not_before.*UtcTime"):
        ekcert.load_certificate(der)
    res = check(der, ek, store)
    assert A.accepted(res), res.problems
    assert any("a time has no seconds" in w and "original bytes" in w for w in res.warnings)
    copy = ekcert.load_certificate(copy_of(der))
    minute = dt.datetime(2016, 6, 7, 12, 12, tzinfo=dt.timezone.utc)
    assert (copy.not_valid_before_utc, copy.not_valid_after_utc) == (minute, minute.replace(year=2036))
    split = ekcert.parse_lenient_intermediate(der, "x")
    assert (split.not_before, split.not_after) == (minute, minute.replace(year=2036))


def test_no_changed_byte_of_an_amd_certificate_is_accepted(ek):  # noqa: F811
    store, key = vendor()
    der = amd(ek[0], key)
    assert A.accepted(check(der, ek, store))
    assert not [i for i in range(len(der)) for x in (0x01, 0xFF) if check(der[:i] + bytes([der[i] ^ x]) + der[i + 1:], ek, store).ok]
    assert A.refused(check(copy_of(der), ek, store), "no trusted issuer found")
    assert A.refused(check(amd(ek[0], A.ca_key()), ek, store), "no trusted issuer found")


@pytest.mark.parametrize("times, tags", [
    ((b"16060712Z", AFTER), (0x17, 0x17)), ((b"1606071212", AFTER), (0x17, 0x17)), ((b"1606071212+0000", AFTER), (0x17, 0x17)),
    ((b"160607121 Z", AFTER), (0x17, 0x17)), ((b"1613071212Z", AFTER), (0x17, 0x17)), ((b"1606071299Z", AFTER), (0x17, 0x17)),
    ((b"201606071212Z", AFTER), (0x18, 0x17)), ((BEFORE, AFTER), (0x18, 0x17)), ((BEFORE, AFTER), (0x04, 0x17)), ((BEFORE,), (0x17,)),
    ((BEFORE, AFTER, AFTER), (0x17, 0x17, 0x17))],
    ids=["no minutes", "no zone", "an offset", "a space", "month 13", "minute 99", "a long year", "a short long year", "no time", "one", "three"])
def test_only_missing_seconds_are_filled_in(ek, times, tags):  # noqa: F811
    store, key = vendor()
    assert A.refused(check(amd(ek[0], key, times, tags), ek, store), "not valid DER X.509")


def test_an_amd_certificate_dated_after_its_issuer_expired_stays_refused(ek):  # noqa: F811
    """The time is used: a CA that has expired counts only for what it signed before (D-043)."""
    store, root_key = vendor()
    inter_key = A.ca_key()
    now = dt.datetime.now(dt.timezone.utc)
    inter = A.make_cert("Vendor Root 2", "Vendor Root", inter_key.public_key(), root_key, ca=True, key_usage=A.CA_KU,
                        not_before=now - dt.timedelta(days=900), not_after=now - dt.timedelta(days=300)).public_bytes(DER)
    name = x509.load_der_x509_certificate(inter).subject.public_bytes()
    for days, ok in ((600, True), (100, False)):
        parts = tbs_parts(ekcert.parse_lenient_intermediate(
            amd(ek[0], inter_key, ((now - dt.timedelta(days=days)).strftime("%y%m%d%H%MZ").encode(), AFTER)), "x").tbs)
        parts[3] = name
        assert check(signed(A._tlv(0x30, b"".join(parts)), inter_key), ek, store, [inter]).ok == ok
