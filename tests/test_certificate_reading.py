"""Certificates that the library warns about or refuses (tgos.policy.measured; DEVELOPMENT.md E-064).

The `db` of the first real PC holds a vendor certificate whose serial number is not positive. The cryptography library warned
about it on the screen and in the journal at every status check, and says that a future release will raise an exception. The
certificates here are made by the tests, with the byte in question changed: no vendor certificate is in the repository.
"""
from __future__ import annotations

import contextlib
import datetime
import hashlib
import struct
import threading
import warnings
from pathlib import Path

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

from test_append_attack import WK, ctx_for, event, genuine
from tgos.agent import agent
from tgos.eventlog import tcg, uefi
from tgos.policy import measured
from tgos.policy.checks import FAIL, EvalContext, eac_v2_verdict, evaluate
from tgos.tpm import ekcert
from tgos.tpm import structures as s

SERIAL = bytes.fromhex("a003020102" "0201")               # version 3, then the tag and the length of a serial of one byte
EC_KEY = bytes.fromhex("06072a8648ce3d0201")              # the key algorithm's OID, id-ecPublicKey
NAME = b"TGOS test vendor"


def certificate(serial: int = 1, *, key_algorithm: bytes = EC_KEY, name: bytes = NAME) -> bytes:
    """A self-signed certificate. The builder refuses what the tests need, so the bytes are changed afterwards; the signature
    then no longer fits, which nobody checks in a db or a MOK list."""
    key = ec.generate_private_key(ec.SECP256R1())
    who = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, NAME.decode())])
    since = datetime.datetime(2020, 1, 1)
    der = (x509.CertificateBuilder().subject_name(who).issuer_name(who).public_key(key.public_key()).serial_number(1)
           .not_valid_before(since).not_valid_after(since + datetime.timedelta(days=9999)).sign(key, hashes.SHA256())
           .public_bytes(serialization.Encoding.DER))
    assert der.count(SERIAL) == 1 and der.count(EC_KEY) == 1 and der.count(NAME) == 2 and len(name) == len(NAME)
    return (der.replace(SERIAL + b"\x01", SERIAL + struct.pack("b", serial)).replace(EC_KEY, key_algorithm)
            .replace(NAME, name))


def signature_data(der: bytes) -> bytes:
    return uefi.guid_bytes(uefi.MICROSOFT_OWNER_GUID) + der


def signature_list(der: bytes) -> bytes:
    return (uefi.guid_bytes(uefi.EFI_CERT_X509_GUID) + struct.pack("<III", 28 + 16 + len(der), 0, 16 + len(der))
            + signature_data(der))


def variable(guid: str, name: str, data: bytes) -> bytes:
    return uefi.guid_bytes(guid) + struct.pack("<QQ", len(name), len(data)) + name.encode("utf-16-le") + data


def log_with_db(*ders: bytes) -> bytes:
    """The genuine Fedora 45 log as firmware would have written it with these certificates added to its db."""
    raw = genuine()
    ev = next(e for e in tcg.parse(raw).by_pcr(7)
              if e.type == tcg.EV_EFI_VARIABLE_DRIVER_CONFIG and e.decoded.name == "db")
    old = event(7, ev.type, ev.data)
    new = event(7, ev.type, variable(ev.decoded.vendor_guid, "db", b"".join(map(signature_list, ders)) + ev.decoded.data))
    assert raw.count(old) == 1
    return raw.replace(old, new)


@contextlib.contextmanager
def library_as_announced():
    """The library's certificate loaders as it says that a future release will be."""
    names = ("load_der_x509_certificate", "load_pem_x509_certificate", "load_pem_x509_certificates")
    loaders = {n: getattr(x509, n) for n in names}

    def strict(load):
        def loader(data, *args):
            with warnings.catch_warnings():
                warnings.filterwarnings("error", message="Parsed a serial number")
                try:
                    return load(data, *args)
                except Warning as w:
                    raise ValueError(f"error parsing the serial number ({w})") from None
        return loader
    for n in names:
        setattr(x509, n, strict(loaders[n]))
    try:
        yield
    finally:
        for n in names:
            setattr(x509, n, loaders[n])


@contextlib.contextmanager
def warnings_seen():
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        yield seen


def checks(mb, ctx=None) -> dict[str, dict]:
    return {c.id: c.to_dict() for c in evaluate(mb, None, WK, ctx or ctx_for(mb))}


def assert_nobody_recognises(der: bytes):
    """The firmware verified something with this certificate, or somebody enrolled it: SB-2 and K-1, or SB-3, fail."""
    control = measured.interpret(tcg.parse(genuine()))
    assert FAIL not in (checks(control)["SB-2"]["status"], checks(control)["SB-3"]["status"], checks(control)["K-1"]["status"])
    db_authority = variable(uefi.EFI_IMAGE_SECURITY_DATABASE, "db", signature_data(der))
    mb = measured.interpret(tcg.parse(genuine() + event(7, tcg.EV_EFI_VARIABLE_AUTHORITY, db_authority)))
    assert mb.authorities[-1].kind == "unparsed" and not mb.authorities[-1].is_certificate
    result = checks(mb)
    assert result["SB-2"]["status"] == FAIL and "unparseable authority" in result["SB-2"]["detail"]
    assert result["K-1"]["status"] == FAIL and "non-certificate authority" in result["K-1"]["detail"]
    assert eac_v2_verdict(evaluate(mb, None, WK, ctx_for(mb)))["state"] == "not_met"
    good = ctx_for(control)
    enrolled = EvalContext(mode="local", log_bound=True, mok_binding=dict.fromkeys(good.mok_binding, "bound"),
                           mok_variables=good.mok_variables | {"MokListRT": good.mok_variables["MokListRT"] + signature_list(der)})
    assert checks(control, enrolled)["SB-3"]["status"] == FAIL


def test_a_vendor_certificate_in_the_db_costs_no_warning_and_changes_no_verdict():
    vendor = [certificate(0), certificate(-1), certificate(-128)]
    with warnings_seen() as seen:
        with contextlib.suppress(ValueError):               # the control: the library warns about such a certificate, or refuses it
            x509.load_der_x509_certificate(vendor[0])
            assert [w for w in seen if "serial number which wasn't positive" in str(w.message)]
    control = measured.interpret(tcg.parse(genuine()))
    log = tcg.parse(log_with_db(*vendor, certificate()))
    assert tcg.check_all(log) == []                         # as firmware measures it: the data fits its digest
    for library in (contextlib.nullcontext, library_as_announced):
        with library(), warnings_seen() as seen:
            mb = measured.interpret(log)
        assert not seen, [str(w.message) for w in seen]
        assert mb == control, library                       # not even a note that the db could not be read
        assert checks(mb) == checks(control)


def test_an_authority_or_enrolled_key_with_such_a_serial_costs_no_warning_and_later_fails_closed():
    """Here the certificate decides something, so it is read. As long as the library reads it, it is named and judged by its
    key; as soon as the library refuses it, it is an authority that nobody can recognise."""
    der = certificate(0)
    try:
        with warnings_seen():
            x509.load_der_x509_certificate(der)
        today = "x509"
    except ValueError:
        today = "unparsed"
    for library, kind in ((contextlib.nullcontext, today), (library_as_announced, "unparsed")):
        with library(), warnings_seen() as seen:
            found = [measured._cert_authority("db", signature_data(der)), measured._cert_authority("Shim", der),
                     *measured.mok_certificates(signature_list(der) + signature_list(certificate()))]
        assert not seen, [str(w.message) for w in seen]
        assert [a.kind for a in found] == [kind, kind, kind, "x509"]
        assert all((a.subject == f"CN={NAME.decode()}") == a.is_certificate == (a.kind == "x509") for a in found)
    with library_as_announced():
        assert_nobody_recognises(der)


@pytest.mark.parametrize("der", [
    pytest.param(certificate(key_algorithm=EC_KEY[:-1] + b"\x7f"), id="a key algorithm that the library does not know"),
    pytest.param(certificate(name=b"TGOS t\xff\xfet vendor"), id="a name that is not valid text"),
])
def test_a_certificate_that_the_library_refuses_late_fails_closed(der):
    """Such a certificate loads, and the exception comes when its key or its name is read. That ended the whole check without a
    verdict. What nobody can read is not well-known."""
    x509.load_der_x509_certificate(der)
    assert_nobody_recognises(der)


def test_only_this_one_warning_is_silenced_and_only_there(monkeypatch):
    load = x509.load_der_x509_certificate

    def talkative(der, *args):
        warnings.warn("Parsed something else that is odd", UserWarning, stacklevel=2)
        return load(der, *args)
    monkeypatch.setattr(x509, "load_der_x509_certificate", talkative)
    der = certificate(0)
    with warnings_seen() as seen:
        before = list(warnings.filters)
        measured._cert_authority("db", signature_data(der))
        assert warnings.filters == before
        assert {str(w.message) for w in seen} == {"Parsed something else that is odd"}
        del seen[:]
        with contextlib.suppress(ValueError):
            load(der)                                       # outside: everybody else still hears about it
            assert "serial number" in str(seen[0].message)


def test_two_threads_that_load_at_once_leave_the_warning_filters_as_they_were(monkeypatch):
    """The verifier answers in threads, and warnings.catch_warnings() changes the filters of the whole process (unless Python
    runs with context-aware warnings). Thread A came in, then B, then A left and restored the filters it had found, and then B
    restored the ones it had found, A's filter among them: that one then stayed for good, and B's certificate was loaded
    without it (status tester F2). Here A waits inside for B, 1 s at most: with one loader at a time, B comes in only after A
    has left."""
    load = x509.load_der_x509_certificate
    a_inside, b_inside, a_left = threading.Event(), threading.Event(), threading.Event()

    def stepping(der, *args):
        if threading.current_thread().name == "A":
            a_inside.set()
            b_inside.wait(timeout=1)
        else:
            b_inside.set()
            a_left.wait(timeout=5)
        return load(der, *args)
    monkeypatch.setattr(x509, "load_der_x509_certificate", stepping)
    payload, found = signature_data(certificate(0)), {}

    def run():
        found[threading.current_thread().name] = measured._cert_authority("db", payload)
        if threading.current_thread().name == "A":
            a_left.set()
    with warnings_seen() as seen:
        before = list(warnings.filters)
        a = threading.Thread(target=run, name="A")
        a.start()
        assert a_inside.wait(timeout=5)
        b = threading.Thread(target=run, name="B")
        b.start()
        a.join()
        b.join()
        assert warnings.filters == before
        assert not seen, [str(w.message) for w in seen]
    assert [found[n].subject for n in "AB"] == [f"CN={NAME.decode()}"] * 2


# --- the same loader for the agent and the EK certificate checks (status tester F4) ----------------------------------------
def online_ek_certificate(tmp_path, monkeypatch, pem: bytes) -> bytes | None:
    """agent._online_ek_certificate() with a TPM vendor's service that sends `pem`."""
    def tools(args, cwd, input_=None):
        if args[0] == "tpm2_getcap":                                          # whose TPM it is (D-468): not one with a service that TGOS names itself
            return b"TPM2_PT_MANUFACTURER:\n  value: \"IBM\"\n"
        assert args[0] == "tpm2_getekcertificate"
        (Path(cwd) / "ek-online.crt").write_bytes(pem)
        return b""
    monkeypatch.setattr(agent, "_run", tools)
    monkeypatch.setattr(agent, "CONFIG", tmp_path / "attestation.conf")      # not there: the vendor's service is asked
    return agent._online_ek_certificate(tmp_path)


def test_the_agent_passes_such_an_ek_certificate_on_quietly_also_if_the_library_refuses_it(tmp_path, monkeypatch, capsys):
    """Whether a certificate is good is the verifier's question, and its answer names what is wrong (D-468)."""
    der = certificate(0)
    with warnings_seen():
        pem = x509.load_der_x509_certificate(der).public_bytes(serialization.Encoding.PEM)
    with warnings_seen() as seen:
        assert online_ek_certificate(tmp_path, monkeypatch, pem) == der
    assert not seen, [str(w.message) for w in seen]
    with library_as_announced(), warnings_seen() as seen:
        assert online_ek_certificate(tmp_path, monkeypatch, pem) == der
    assert not seen and capsys.readouterr() == ("", "")


def test_the_ek_certificate_checks_read_such_certificates_quietly(tmp_path):
    """The trust files at the verifier's start, the EK certificate that the agent sends, and the chain from the TPM."""
    der = certificate(0)
    with warnings_seen():
        pem = x509.load_der_x509_certificate(der).public_bytes(serialization.Encoding.PEM)
    (tmp_path / "a.der").write_bytes(der)
    (tmp_path / "a.pem").write_bytes(pem)
    ek = s.parse_public((Path(__file__).parent / "vectors" / "fc45-generic" / "ek.pub").read_bytes())
    with warnings_seen() as seen:
        store = ekcert.TrustStore()
        for name in ("a.der", "a.pem"):
            store.add_file(tmp_path / name, "physical", label=name)
            store.add_file(tmp_path / name, "physical", as_intermediate=True)
        res = ekcert.validate_ek_certificate(der, ek, store, extra_intermediates=[der])
    assert not seen, [str(w.message) for w in seen]
    assert [(a.display, a.lenient) for a in store.anchors] == [(f"CN={NAME.decode()}", False)] * 2
    assert len(store.intermediates) == 2
    assert "EK certificate public key does not match the TPM's endorsement key" in res.problems
    with library_as_announced(), warnings_seen() as seen:                    # still fails closed when the library refuses
        res = ekcert.validate_ek_certificate(der, ek, store)
    assert not seen and res.trust == "untrusted" and any("not valid DER X.509" in p for p in res.problems), res
