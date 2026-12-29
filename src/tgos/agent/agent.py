"""TGOS attestation agent (attester side). Runs as root on the machine being attested.

It never decides anything: it gathers TPM-signed evidence plus the logs needed to interpret it, and hands them
to an independent verifier. TPM operations use tpm2-tools (the standard, packaged implementation).
"""
from __future__ import annotations

import base64
import binascii
import contextlib
import fcntl
import hashlib
import http.client
import ipaddress
import json
import os
import re
import stat
import struct
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

import yaml

from .. import __version__, attestconf
from ..eventlog import ima, systemd_log, tcg
from ..evidence import (QUOTE_BANK, QUOTE_PCRS, Evidence, b64, derive_nonce, runtime_to_dict, strict_b64decode,
                        strict_json_loads, unb64, verifier_url_problem)
from ..status import collectors
from ..tpm import keyproof

STATE = Path(os.environ.get("TGOS_STATE", "/var/lib/tgos"))
EK_CERT_NV_RSA = "0x01c00002"
STORED_CERT = "ek.crt"                            # in the work directory: the TPM itself gave the certificate
EK_CERT_NV_ECC = "0x01c0000a"


TOOL_TIMEOUT = 120
# The TPM maker's certificate service is asked over the internet. If it does not answer, the attestation goes on with the
# certificate kept from before (D-468) or without one, and that must end well before tgos-attest.service's TimeoutStartSec=180, which leaves no record (KI-203).
TOOL_TIMEOUTS = {"tpm2_getekcertificate": 30}
NO_ONLINE_CERT = "no-online-certificate.txt"      # in the work directory: why the maker's service gave none
KEPT_EK_CERT = "ek-certificate.der"               # in STATE/aks: the one that the maker's service gave for this TPM's EK (D-468)
KEPT_FOR = 30 * 24 * 3600                         # seconds until the service is asked again; if it gives none then, the kept one counts on
REFUSED_FOR = 3600                                # the same for one that a verifier refused: a maker that has no better one is not asked at every proof
NONE_FOR = 600                                    # and in `tgos session` after the maker gave none (many_proofs): a game's questions do not each wait for it
KEPT_MAX = 16 * 1024                              # bytes; a verifier takes no larger certificate
TRY_AGAIN = "Check the internet connection and try again later: once TGOS has the certificate, it keeps it"
ANSWERED = "The service answered, so the internet connection works. Either it is out of order at the moment, and trying again later helps, or it has no certificate for this TPM"
# The makers' services, by the TPM's maker: tpm2_getekcertificate's letter for the way each one is asked, and its address, as the tool has them.
SERVICES = {"INTC": ("i", "https://ekop.intel.com/ekcertservice/"), "AMD": ("a", "https://ftpm.amd.com/pki/aia/")}
NO_SERVICE = "No EK server address found"         # the tool's word for any other maker, before it asks anybody
SERVICE_ERROR = "HTTP response code said error"   # curl's word for an answer that is an error (404 for a certificate that is not there, 503, ...)
NO_FIELD = "Unexpected EK cert response"         # the tool's word for an answer without a certificate in it
OWN_SEED = ("This TPM says that it made its key itself (tpmGeneratedEPS), and Intel gives no certificate for such a key. Intel's advisory says what to do: "
            "https://www.intel.com/content/www/us/en/security-center/advisory/intel-sa-00086.html (recovery tools: https://github.com/intel/INTEL-SA-00086-Linux-Recovery-Tools)")
_NONE: dict[bytes, tuple[float, str]] | None = None       # in many_proofs(): a TPM's EK -> when the maker's service gave no certificate for it, and what is said of it


class AgentError(RuntimeError):
    pass


class VerifierAway(AgentError):
    """The verifier did not answer, broke off, or was at its limit. It says nothing about this PC or its keys: trying again may help."""


def _run(args: list[str], cwd: Path, input_: bytes | None = None) -> bytes:
    env = dict(os.environ, TPM2TOOLS_TCTI=os.environ.get("TPM2TOOLS_TCTI", "device:/dev/tpmrm0"))
    limit = TOOL_TIMEOUTS.get(args[0], TOOL_TIMEOUT)
    try:
        p = subprocess.run(args, cwd=cwd, input=input_, capture_output=True, env=env, timeout=limit)
    except subprocess.TimeoutExpired:   # not an OSError: it used to end `tgos attest` with exit code 1 (audit VER-4)
        raise AgentError(f"{args[0]} did not finish within {limit} s") from None
    if p.returncode != 0:
        raise AgentError(f"{' '.join(args)} failed: {p.stderr.decode(errors='replace').strip()}")
    return p.stdout


def _policy_session(w: Path) -> None:
    _run(["tpm2_startauthsession", "--policy-session", "-S", "s.ctx"], w)
    _run(["tpm2_policysecret", "-S", "s.ctx", "-c", "e"], w)


def split_der_sequence(blob: bytes, limit: int = 16) -> list[bytes]:
    """Split concatenated DER certificates (TCG EK chain NV indices hold them back to back, 0xFF padded)."""
    out, pos = [], 0
    while pos + 4 <= len(blob) and blob[pos] == 0x30 and len(out) < limit:
        first = blob[pos + 1]
        if first < 0x80:
            hdr, ln = 2, first
        else:
            n = first & 0x7F
            hdr, ln = 2 + n, int.from_bytes(blob[pos + 2:pos + 2 + n], "big")
        out.append(blob[pos:pos + hdr + ln])
        pos += hdr + ln
    return out


def read_ek_chain(w: Path) -> list[bytes]:
    """Certificates the TPM stores for its EK chain (TCG EK Credential Profile indices 0x01C00100-0x01C001FF).

    Needed for Intel PTT On-Die-CA platforms, whose per-chip issuing CAs exist only inside the TPM."""
    try:
        handles = yaml.safe_load(_run(["tpm2_getcap", "handles-nv-index"], w).decode()) or []
    except (AgentError, yaml.YAMLError, UnicodeDecodeError):   # unreadable output means no chain, as no output does
        return []
    if not isinstance(handles, list):
        return []
    blob = b""
    for h in sorted(int(str(x), 16) if isinstance(x, str) else int(x) for x in handles):
        if 0x01C00100 <= h <= 0x01C001FF:
            try:
                _run(["tpm2_nvread", f"0x{h:08x}", "-o", "chain.bin"], w)
                blob += (w / "chain.bin").read_bytes()
            except AgentError:
                continue
    return split_der_sequence(blob)


def _first_der(raw: bytes) -> bytes | None:
    """The NV index is often larger than the certificate (0xFF padding). Take exactly one DER element by its encoded
    length - never strip bytes, a genuine certificate may end in 0xFF (review agent-2/verifier-8). Some TPMs hold it inside one
    OCTET STRING (D-468)."""
    if raw[:1] == b"\x04":
        held = _first_element(raw)
        raw = b"" if held is None else held[1]
    element = _first_element(raw) if raw[:1] == b"\x30" else None
    return None if element is None else element[0]


def _first_element(raw: bytes) -> tuple[bytes, bytes] | None:
    """The DER element at the start of `raw`, and its content; None if it is cut off."""
    if len(raw) < 4:
        return None
    first = raw[1]
    if first < 0x80:
        hdr, length = 2, first
    else:
        n = first & 0x7F
        if not 1 <= n <= 3 or len(raw) < 2 + n:
            return None
        hdr, length = 2 + n, int.from_bytes(raw[2:2 + n], "big")
    total = hdr + length
    return (raw[:total], raw[hdr:total]) if total <= len(raw) else None


def _sent_certificate(raw: bytes) -> bytes | None:
    """What tpm2_getekcertificate wrote, as DER, or None. It writes AMD's answer as it came, and Intel's as PEM after an empty
    line (KI-542). Whether a certificate is good is the verifier's question."""
    text = raw.strip()
    if text.startswith(b"-----BEGIN CERTIFICATE-----"):
        body = b"".join(text.split(b"-----")[2].split())
        try:
            raw = base64.b64decode(body + b"=" * (-len(body) % 4), validate=True)
        except binascii.Error:
            return None
    return _first_der(raw)


def _tpm_maker(w: Path) -> str:
    """The TPM's maker as its four letters say ("INTC", "AMD", "IFX", ...), or "" if it cannot be read."""
    try:
        said = yaml.safe_load(_run(["tpm2_getcap", "properties-fixed"], w).decode())["TPM2_PT_MANUFACTURER"]["raw"]
        return int(said).to_bytes(4, "big").rstrip(b"\0 ").decode("ascii")
    except (AgentError, yaml.YAMLError, ValueError, TypeError, KeyError, OverflowError):       # a UnicodeDecodeError is a ValueError
        return ""


@contextlib.contextmanager
def many_proofs():
    """While one process makes many proofs in a row (`tgos session`): a maker's service that gave no certificate is not asked again for NONE_FOR seconds,
    because an answer can take half a minute. A proof that somebody starts by hand always asks."""
    global _NONE
    _NONE = {}
    try:
        yield
    finally:
        _NONE = None


def _made_its_own_seed(w: Path) -> bool:
    """Whether the TPM says that it made its endorsement seed itself (TPMA_PERMANENT.tpmGeneratedEPS). tpm2_getekcertificate asks this of Intel's TPMs
    and then stops with Intel's advisory (INTEL-SA-00086); with -x it does not ask."""
    try:
        return yaml.safe_load(_run(["tpm2_getcap", "properties-variable"], w).decode())["TPM2_PT_PERMANENT"]["tpmGeneratedEPS"] == 1
    except (AgentError, yaml.YAMLError, ValueError, TypeError, KeyError):
        return False


def _kept_copy(ek: bytes) -> tuple[bytes | None, float]:
    """The certificate kept of the maker's service and its age in seconds, or None: only a plain file with one for this TPM's EK."""
    from ..tpm.ekcert import certifies
    kept = STATE / "aks" / KEPT_EK_CERT
    with contextlib.suppress(OSError):
        found = kept.stat()
        if stat.S_ISREG(found.st_mode) and found.st_size <= KEPT_MAX and certifies(copy := kept.read_bytes(), ek):
            return copy, time.time() - found.st_mtime
    return None, 0.0


def _maker_ek_certificate(w: Path) -> bytes | None:
    """The certificate for w/ek.pub from the maker's service, or the copy kept of it (D-468): with the copy a proof does not need
    the service, which can be down or blocked, and the maker does not see each one. The copy counts only while it is for this
    TPM's EK, so another TPM asks again. A copy that a verifier refused is old at once (_refused_ek_certificate)."""
    from ..tpm.ekcert import certifies
    ek, kept = (w / "ek.pub").read_bytes(), STATE / "aks" / KEPT_EK_CERT
    copy, age = _kept_copy(ek)
    if copy is not None and 0 <= age < KEPT_FOR:
        return copy
    sent = _online_ek_certificate(w)
    good = sent is not None and certifies(sent, ek)
    with contextlib.suppress(OSError):                      # a copy that cannot be kept stops no attestation
        if good and sent != copy:                           # the same one again needs no room on a full disk
            _private_dir(kept.parent)
            _write_atomic(kept, sent)
        elif copy is not None:
            os.utime(kept)                                  # do not wait for a service that is away at every attestation
    return sent if good or copy is None else copy


def _refused_ek_certificate(ek: bytes, sent: bytes | None, since: float) -> bool:
    """A verifier refused `sent`, which came from the maker's service at the monotonic time `since`. Whether the next proof can have another one: the
    copy on the disk is another one by now (a second run on this PC got it), or the maker may have a better one. So a copy that the service gave,
    or was last asked about, more than an hour ago is old at once, and the service is asked at the next proof."""
    kept = STATE / "aks" / KEPT_EK_CERT
    copy, age = _kept_copy(ek)
    if copy is None or copy != sent and not 0 <= age < KEPT_FOR:           # what was sent is not kept (a full disk, one for another TPM)
        return time.monotonic() - since >= REFUSED_FOR
    if copy != sent:
        return True
    if 0 <= age < REFUSED_FOR:
        return False
    try:
        os.utime(kept, (0, 0))
    except OSError:
        with contextlib.suppress(OSError):
            kept.unlink()
    return True


def _online_ek_certificate(w: Path) -> bytes | None:
    """fTPMs (AMD, some Intel PTT) often keep the EK certificate on the vendor's service instead of in NV.
    tpm2_getekcertificate derives the lookup key from the EK public key (the same thing Windows does). It is told whom to ask and how, and to leave
    the TPM alone (-x): version 5.8 otherwise reads the certificates in the TPM first, and after one for another key (an ECC one) it puts
    as many bytes of its memory in front of the service's answer, or ends with an error (KI-542).
    Disable with ONLINE_EK_CERT=no in /etc/tgos/attestation.conf if contacting the vendor is unwanted; any value but
    1, yes, true or on, and a file that cannot be read, disables it too (tgos.attestconf, audit L-5)."""
    why, ek = w / NO_ONLINE_CERT, b""
    if not _config().online_ek_cert:
        why.write_text("the maker's service was not asked (ONLINE_EK_CERT in /etc/tgos/attestation.conf)")
        return None
    with contextlib.suppress(OSError):
        ek = (w / "ek.pub").read_bytes()
    when, before = (_NONE or {}).get(ek, (0.0, ""))
    if before and time.monotonic() - when < NONE_FOR:
        why.write_text(before)
        return None

    def none(text: str) -> None:
        said = f"the maker's service gave none. {OWN_SEED}" if ANSWERED in text and maker == "INTC" and _made_its_own_seed(w) else text
        if _NONE is not None:
            _NONE[ek] = time.monotonic(), said
        why.write_text(said)
    maker = _tpm_maker(w)
    try:
        letter, address = SERVICES.get(maker, ("", ""))
        _run(["tpm2_getekcertificate", *(("-x", "-E", letter) if address else ()), "-u", "ek.pub", "-o", "ek-online.crt", *((address,) if address else ())], w)
    except AgentError as exc:
        said = str(exc)
        return none(f"TGOS knows no web service of its maker that has it: {_cut(said)}" if NO_SERVICE in said else
                    f"the maker's service gave none: {_cut(said)}. {ANSWERED if any(x in said for x in (SERVICE_ERROR, NO_FIELD)) else TRY_AGAIN}")
    raw = b""
    with contextlib.suppress(OSError):
        raw = (w / "ek-online.crt").read_bytes()
    cert = _sent_certificate(raw)
    if cert is None:
        start = _cut(ascii(raw[:60].decode("latin-1")))         # the service's own words: a network's sign-in page fails at the check of the server's name
        return none(f"the maker's service answered with {f'something that is no certificate: {start}' if raw.strip() else 'nothing'}. {ANSWERED}")
    return cert


def _write_atomic(path: Path, data: bytes, mode: int = 0o600) -> None:
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    try:
        os.fchmod(fd, mode)
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def _create_ak(w: Path, akpub: Path, akpriv: Path) -> None:
    _run(["tpm2_createak", "-C", "ek.ctx", "-c", "ak.ctx", "-G", "rsa", "-g", "sha256", "-s", "rsassa",
          "-u", "ak.pub", "-r", "ak.priv", "-n", "ak.name"], w)
    _write_atomic(akpriv, (w / "ak.priv").read_bytes())
    _write_atomic(akpub, (w / "ak.pub").read_bytes(), 0o644)


_UNRESERVED = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-._~")


def _path_identity(path: str) -> str:
    """A URL path as RFC 3986 section 6.2.2 compares it: escapes of unreserved characters decoded, other escapes in upper
    case, "." and ".." segments removed; then without a trailing slash."""
    def escape(m: re.Match) -> str:
        c = chr(int(m[1], 16))
        return c if c in _UNRESERVED else "%" + m[1].upper()
    out: list[str] = []
    for seg in re.sub(r"%([0-9A-Fa-f]{2})", escape, path).split("/"):
        if seg == ".":
            continue
        if seg == "..":
            if len(out) > 1:
                out.pop()
            continue
        out.append(seg)
    return "/".join(out).rstrip("/")


def _host_identity(host: str) -> str:
    """A host in lower case and without a final dot; an IP address in its short form; a name with letters outside ASCII
    in its IDNA form (Python's codec, IDNA 2003). An IPv4 address in a short spelling such as 127.1 stays as written."""
    host = host.lower().rstrip(".")
    try:
        ip = ipaddress.ip_address(host)
        return f"[{ip.compressed}]" if ip.version == 6 else ip.compressed
    except ValueError:
        pass
    if not host.isascii():
        try:
            host = host.encode("idna").decode("ascii")
        except UnicodeError:
            pass
    return host


def verifier_identity(verifier: str) -> str:
    """The verifier as one text, whatever its spelling: scheme, host (_host_identity), port (the scheme's default when
    the URL names none) and path (_path_identity). User info is not part of it; verifier_url_problem refuses a query or
    a fragment. One verifier is one URL: two verifiers behind one URL, with two signing keys, share an AK."""
    u = urlsplit(verifier)
    scheme = u.scheme.lower()
    port = u.port or {"https": 443, "http": 80}.get(scheme, 0)
    return f"{scheme}://{_host_identity(u.hostname or '')}:{port}{_path_identity(u.path)}"


def ak_home(verifier: str) -> Path:
    """Where `tgos attest` keeps the AK it uses with `verifier`. Each verifier gets its own AK, so the results of two
    verifiers name two AKs and `subject.ak_name` does not link them (D-182, TGOS-PRIV-1). The directory's name is a
    digest of verifier_identity(), so the state directory does not list the verifiers by name."""
    identity = verifier_identity(verifier).encode("utf-8", "backslashreplace")
    digest = hashlib.sha256(b"tgos-ak-per-verifier-v1\0" + identity).hexdigest()
    return STATE / "aks" / digest[:32]


def _private_dir(path: Path) -> None:
    """Create `path` and its missing parents below STATE with mode 0700, and set 0700 on those that exist already
    (Path.mkdir gives parents the umask's mode). STATE itself keeps its mode: TGOS's tmpfiles rule makes it 0755, so that
    the dashboard can read the saved result (review RA80-7)."""
    STATE.mkdir(parents=True, exist_ok=True, mode=0o700)
    for d in reversed([path, *path.parents]):
        if STATE in d.parents:
            d.mkdir(exist_ok=True, mode=0o700)
            os.chmod(d, 0o700)


def _stored_ek_certificate(w: Path) -> bytes | None:
    """The certificate that the TPM stores for this EK, the RSA key of the lower range. (0x01c00012 is the place for the key of the higher range,
    which is another key: TCG EK Credential Profile.)"""
    with contextlib.suppress(AgentError, OSError):
        _run(["tpm2_nvread", EK_CERT_NV_RSA, "-o", STORED_CERT], w)
        if (cert := _first_der((w / STORED_CERT).read_bytes())) is not None:
            return cert
    with contextlib.suppress(OSError):
        (w / STORED_CERT).unlink()
    return None


def prepare_keys(w: Path, home: Path | None = None) -> tuple[bytes, bytes | None, bytes]:
    """Recreate the EK (deterministic from the TPM's endorsement seed) and load or create the AK kept in `home`.

    `tgos attest` passes ak_home(verifier), so each verifier has its own AK (D-182). Without `home` the AK is the one in
    STATE itself, which `tgos attest` used for every verifier up to E-380; the lab's malicious agent
    (lab/suite/guest/tamper_agent.py) still uses that one."""
    _run(["tpm2_createek", "-c", "ek.ctx", "-G", "rsa", "-u", "ek.pub"], w)
    cert = _stored_ek_certificate(w)
    if cert is None:
        cert = _maker_ek_certificate(w)
    home = STATE if home is None else home
    _private_dir(home)
    akpub, akpriv = home / "ak.pub", home / "ak.priv"
    # Two runs at once (the dashboard's and a command's) must not make two AKs for one verifier, or leave a pair whose
    # halves come from two keys (review RA80-3): the rest holds the lock of that verifier's directory.
    lock = os.open(home / "ak.lock", os.O_WRONLY | os.O_CREAT | os.O_CLOEXEC, 0o600)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX)
        ek_pub, ak_pub = _load_or_create_ak(w, akpub, akpriv)
        return ek_pub, cert, ak_pub
    finally:
        os.close(lock)


def _load_or_create_ak(w: Path, akpub: Path, akpriv: Path) -> tuple[bytes, bytes]:
    """The EK public area and the AK public area, with the AK loaded as ak.ctx in `w`: the stored AK, or a new one."""
    loaded = False
    if akpub.exists() and akpriv.exists():
        (w / "ak.pub").write_bytes(akpub.read_bytes())
        (w / "ak.priv").write_bytes(akpriv.read_bytes())
        _policy_session(w)
        try:
            _run(["tpm2_load", "-C", "ek.ctx", "-u", "ak.pub", "-r", "ak.priv", "-c", "ak.ctx", "-P", "session:s.ctx"], w)
            loaded = True
        except AgentError:
            # e.g. endorsement seed changed (TPM cleared) or a damaged file: keep the old blobs aside, start over (agent-5)
            stamp = int(time.time())
            akpub.rename(akpub.with_name(f"ak.pub.unusable-{stamp}"))
            akpriv.rename(akpriv.with_name(f"ak.priv.unusable-{stamp}"))
        finally:
            _run(["tpm2_flushcontext", "s.ctx"], w)
    if not loaded:
        _create_ak(w, akpub, akpriv)
    return (w / "ek.pub").read_bytes(), (w / "ak.pub").read_bytes()


def activate(w: Path, credential_file: bytes) -> bytes:
    (w / "cred.blob").write_bytes(credential_file)
    _policy_session(w)
    try:
        _run(["tpm2_activatecredential", "-c", "ak.ctx", "-C", "ek.ctx", "-i", "cred.blob", "-o", "secret.bin",
              "-P", "session:s.ctx"], w)
    finally:
        _run(["tpm2_flushcontext", "s.ctx"], w)
    return (w / "secret.bin").read_bytes()


def key_challenges(sess: dict) -> list[dict[str, bytes]] | None:
    """The keys with which the verifier wants the AK certified (tpm/keyproof.py, D-365), or None from a verifier before 0.9,
    which asks for no key proof."""
    asked = sess.get("key_challenges")
    if asked is None:
        return None
    try:
        if len(asked) > keyproof.MAX_ANSWERS:
            raise ValueError(f"more than {keyproof.MAX_ANSWERS}")
        out = [{part: strict_b64decode(c[part]) for part in ("public", "private", "seed")} for c in asked]
        if any(len(blob) > keyproof.MAX_MESSAGE for c in out for blob in c.values()):
            raise ValueError(f"one is longer than {keyproof.MAX_MESSAGE} bytes")
        if not all(keyproof.is_challenge(c["public"]) for c in out):
            raise ValueError("one is not the kind of key that a TGOS verifier makes, and this TPM uses no other")
        return out
    except (KeyError, TypeError, ValueError) as exc:
        raise AgentError(f"verifier answer has unusable key_challenges: {_cut(str(exc))}") from None


def prove_key(w: Path, challenges: list[dict[str, bytes]]) -> list[tuple[bytes, bytes]]:
    """The TPM's own statement that the AK is in it, once with each of the verifier's keys: the TPM takes the key in under
    the EK (TPM2_Import) and certifies the AK with it (TPM2_Certify). Nothing of the key stays in the TPM."""
    answers = []
    for challenge in challenges:
        for part, blob in challenge.items():
            (w / f"proof.{part}").write_bytes(blob)
        for args in (["tpm2_import", "-C", "ek.ctx", "-u", "proof.public", "-i", "proof.private", "-s", "proof.seed", "-r", "proof.priv"],
                     ["tpm2_load", "-C", "ek.ctx", "-u", "proof.public", "-r", "proof.priv", "-c", "proof.ctx"]):
            _policy_session(w)
            try:
                _run([*args, "-P", "session:s.ctx"], w)
            finally:
                _run(["tpm2_flushcontext", "s.ctx"], w)
        _run(["tpm2_certify", "-c", "ak.ctx", "-C", "proof.ctx", "-g", "sha256", "-o", "proof.msg", "-s", "proof.sig"], w)
        answers.append(((w / "proof.msg").read_bytes(), (w / "proof.sig").read_bytes()))
    return answers


def prove_key_or_say_why(w: Path, challenges: list[dict[str, bytes]]) -> list[tuple[bytes, bytes]]:
    """prove_key(), or no answer at all if the TPM does not do one of the steps: the verifier then says in its result what is
    missing, which helps more than an attestation that ends here."""
    try:
        return prove_key(w, challenges)
    except AgentError as exc:
        print(f"tgos attest: this PC's TPM did not certify the attestation key: {_cut(str(exc))}", file=sys.stderr)
        return []


def quote(w: Path, nonce: bytes) -> tuple[bytes, bytes, dict[str, dict[int, bytes]]]:
    sel = f"{QUOTE_BANK}:" + ",".join(map(str, QUOTE_PCRS))
    # -o makes tpm2_quote read the PCRs right after quoting and include them in its YAML output.
    out = _run(["tpm2_quote", "-c", "ak.ctx", "-l", sel, "-q", nonce.hex(), "-m", "quote.msg", "-s", "quote.sig",
                "-o", "quote.pcrs", "-g", "sha256"], w)
    try:   # yaml.YAMLError is no ValueError: it used to end `tgos attest` with exit code 1 (audit VER-4)
        doc = yaml.safe_load(out.decode())
    except (yaml.YAMLError, UnicodeDecodeError) as exc:
        raise AgentError(f"tpm2_quote output is not readable: {exc}") from None
    if not isinstance(doc, dict) or not isinstance(doc.get("pcrs"), dict) or not doc["pcrs"]:
        raise AgentError("tpm2_quote did not report PCR values")
    try:
        pcrs = {bank: {int(k): int(v).to_bytes(32 if bank == "sha256" else 20, "big") for k, v in vals.items()}
                for bank, vals in doc["pcrs"].items()}
    except (AttributeError, TypeError, ValueError, OverflowError) as exc:
        raise AgentError(f"tpm2_quote reported unreadable PCR values: {exc}") from None
    return (w / "quote.msg").read_bytes(), (w / "quote.sig").read_bytes(), pcrs


def read_ima_log(path: str = ima.MEASUREMENTS) -> bytes | None:
    """The IMA measurement list, read AFTER the quote: it only grows, so it then holds every entry the quoted PCR 10
    covers, and the verifier binds the shortest prefix that reproduces the quote. None if IMA is absent/unreadable
    (the verifier then reports the boot_aggregate seal as 'no-ima-evidence' and cannot pass PCR 7/8/9/14 checks)."""
    try:
        return Path(path).read_bytes()
    except OSError:
        return None


CONFIG = Path(os.environ.get("TGOS_ATTESTATION_CONF", str(attestconf.PATH)))
# Bounds on what a verifier, or whoever answers in its place, can make the agent hold, print or save (audit L-2). A
# genuine signed result has 17 to 31 KB (the real PC's, and the largest the audit could make the verifier sign).
MAX_ANSWER = 4 * 1024 * 1024       # bytes of one answer, read before anything else is done with it
MAX_SAVED = MAX_ANSWER             # bytes of latest.json as written (indent 2); `tgos status` reads no more
MAX_ERROR_BODY = 64 * 1024         # bytes of an error answer read to find its "error" text
MAX_REASON = 300                   # characters of a verifier's text kept in an error message


def _config() -> attestconf.AttestationConf:
    """/etc/tgos/attestation.conf (CONFIG), read by tgos.attestconf: the same rules for the agent, `tgos status`,
    `tgos verify-result` and the dashboard (audit L-5)."""
    return attestconf.load(CONFIG)


def _cut(text: str, limit: int = MAX_REASON) -> str:
    """A verifier's text for one line of a terminal: no escape sequence of it reaches one (review RB-10), and no line that looks like TGOS's own."""
    text = "".join(c if c.isprintable() else repr(c)[1:-1] for c in text)
    return text if len(text) <= limit else f"{text[:limit]}... [{len(text)} characters]"


def _bounded_json(doc, limit: int) -> bytes | None:
    """json.dumps(doc, indent=2), or None as soon as it would pass `limit` bytes. Indentation grows with nesting, so a
    small answer can make a huge file; this never builds more than `limit` bytes (audit L-2)."""
    chunks, size = [], 0
    for chunk in json.JSONEncoder(indent=2).iterencode(doc):    # ensure_ascii: characters are bytes
        size += len(chunk)
        if size > limit:
            return None
        chunks.append(chunk)
    return "".join(chunks).encode()


def latest_path() -> Path:
    """Where `tgos attest` keeps the last result (STATE follows TGOS_STATE; default /var/lib/tgos)."""
    return Path(os.path.join(str(STATE), "attestation", "latest.json"))


# E-382 (D-184): what `tgos attest --json` prints, the answer that a launcher or a player hands to a relying party. The
# start's boot_id is the same at every verifier during one start, and received_at by this PC's clock shows how far its
# clock is from the verifier's; both stay in latest.json for `tgos status` and the dashboard, and are not printed.
PRINTED = ("result", "signature", "verifier_public_key", "signature_alg", "agent_check", "authenticated", "verifier_url")


def for_relying_party(signed: dict) -> dict:
    """The signed result and the annotations that name no PC, in that order."""
    return {k: signed[k] for k in PRINTED if k in signed}


def current_boot_id() -> str | None:
    try:
        return Path("/proc/sys/kernel/random/boot_id").read_text().strip() or None
    except OSError:
        return None


def _save_latest(result: dict, data: bytes, pinned_key: str | None, configured_key: str | None) -> None:
    """Save `result` as latest.json, unless that would lose a better one: the configured verifier's for one of another verifier, or the one of a
    later quote of this start, because an attestation that a sleep or the network held up can end after the next one (`quoted_at` is the
    PC's uptime at the quote; `issued_at` says only when a verifier judged it)."""
    if configured_key and pinned_key != configured_key:
        print(f"tgos attest: not saved, because {CONFIG} names another verifier (--json prints the result)", file=sys.stderr)
        return
    latest = latest_path()
    latest.parent.mkdir(parents=True, exist_ok=True)
    lock = os.open(latest.with_name("latest.lock"), os.O_WRONLY | os.O_CREAT | os.O_CLOEXEC, 0o600)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            saved = strict_json_loads(latest.read_bytes())
            later = saved["boot_id"] == result["boot_id"] and saved["quoted_at"] > result["quoted_at"]
        except (OSError, ValueError, KeyError, TypeError):
            later = False
        if later:
            print("tgos attest: not saved, because a later attestation of this start is saved already", file=sys.stderr)
        else:
            _write_atomic(latest, data, 0o644)
    finally:
        os.close(lock)


def check_pinned_key(pinned_key: str | None) -> str | None:
    """None, or the pinned key if it is a base64 Ed25519 public key; anything else is refused before any TPM work or
    network traffic (a typo must not silently degrade to an unauthenticated run)."""
    if not pinned_key:
        return None
    try:
        raw = strict_b64decode(pinned_key)       # one spelling, as verify_result_signature reads it (review RV-3)
    except (binascii.Error, ValueError):
        raw = b""
    if len(raw) != 32:
        raise AgentError("VERIFIER_PUBLIC_KEY / --verifier-key is not a base64 Ed25519 public key (32 bytes)")
    return pinned_key


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: D401, ANN001
        return None   # never follow: a redirect could move the exchange to another host or to plain http


# --- Who answers a plain-http verifier (audit L-1, D-070) ------------------------------------------------------------
# Any process of any user can listen on a loopback port from net.ipv4.ip_unprivileged_port_start (1024) up, the
# development verifier's 8080 included. Over plain http the agent therefore sends nothing until it knows that the socket
# that took THIS connection belongs to root or to the agent's own user. TCP has no SO_PEERCRED; the kernel's
# /proc/net/tcp and tcp6 list every socket with its 4-tuple, state and owner. The other end of a connection is the one
# entry whose local address is this socket's peer and whose remote address is this socket's own: one socket, fixed
# while the connection lasts, so a listener that comes or goes afterward cannot take it over. Its uid is the uid of
# the process that created the listening socket (an accepted socket inherits it), and only root can set it to root.
PROC_NET = "/proc/net"
TCP_ESTABLISHED, TCP_SYN_RECV = 0x01, 0x03    # live ends only: a TIME_WAIT entry is printed with uid 0 whoever owned it


def _trusted_listener_uids() -> set[int]:
    return {0, os.geteuid()}       # root, and the agent's own user, who could read what it sends anyway


def _endpoint(sockaddr) -> tuple:
    """(address, port) of a socket address, an IPv4-mapped IPv6 address as IPv4."""
    ip = ipaddress.ip_address(sockaddr[0].split("%")[0])
    if ip.version == 6 and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    return ip, int(sockaddr[1])


def _proc_net_endpoint(text: str) -> tuple:
    """'0100007F:1F90' -> (127.0.0.1, 8080). The kernel prints each 32-bit word of the address in host byte order."""
    addr, port = text.split(":")
    raw = b"".join(struct.pack("=I", int(addr[i:i + 8], 16)) for i in range(0, len(addr), 8))
    ip = ipaddress.ip_address(raw)
    if ip.version == 6 and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    return ip, int(port, 16)


def _server_end_uid(here, there, proc_net: str = PROC_NET) -> int | None:
    """The uid that owns the other end of the TCP connection from `here` to `there` ((address, port) pairs), or None
    when no live end is listed."""
    here, there = _endpoint(here), _endpoint(there)
    for name in ("tcp", "tcp6"):
        try:
            with open(os.path.join(proc_net, name), encoding="ascii") as f:
                lines = f.read().splitlines()[1:]
        except (OSError, UnicodeDecodeError):     # tcp6 is missing when IPv6 is off
            continue
        for line in lines:
            fields = line.split()
            try:
                if (int(fields[3], 16) in (TCP_ESTABLISHED, TCP_SYN_RECV) and _proc_net_endpoint(fields[1]) == there
                        and _proc_net_endpoint(fields[2]) == here):
                    return int(fields[7])
            except (IndexError, ValueError):
                continue
    return None


def listener_problem(sock) -> str | None:
    """Why the other end of this connected socket must not get the request, or None."""
    here, there = sock.getsockname(), sock.getpeername()
    uid = None
    for _ in range(20):              # with SYN cookies the server's end appears only when it has the last ACK
        uid = _server_end_uid(here, there)
        if uid is not None:
            break
        time.sleep(0.05)
    where = f"{there[0]}:{there[1]}"
    allow = ("Run the verifier as root, use https://, or allow plain http for a verifier you started yourself "
             "(--allow-insecure-http, or ALLOW_INSECURE_HTTP=yes in /etc/tgos/attestation.conf)")
    if uid is None:
        return (f"refusing to send to the plain-http verifier at {where}: the kernel lists no live socket for the other "
                f"end of this connection, so who owns it cannot be told. {allow}")
    if uid not in _trusted_listener_uids():
        return (f"refusing to send to the plain-http verifier at {where}: the socket that answered belongs to uid {uid}, "
                f"not to root. Any local user can listen on a loopback port, and the EK certificate, the event log and "
                f"the quote would go to that user (audit L-1). {allow}")
    return None


class _CheckedHTTPConnection(http.client.HTTPConnection):
    def connect(self):
        super().connect()                        # the TCP handshake only: nothing has been sent yet
        problem = listener_problem(self.sock)
        if problem:
            self.close()
            raise AgentError(problem)


class _CheckedHTTPHandler(urllib.request.HTTPHandler):
    """Plain http: the listener check, unless the request carries check_listener = False (plain http allowed)."""
    def http_open(self, req):
        checked = getattr(req, "check_listener", True)
        if checked and req.has_proxy():
            # An http_proxy in the environment (urllib reads it at import) would make the check judge the proxy's socket,
            # and a root-run proxy would pass it on to whoever listens on the verifier's port (review RL-1). The check is
            # for a loopback verifier, so no proxy is wanted: refuse, and say how to go on. https is not affected.
            raise AgentError(f"refusing to send to the plain-http verifier at {req.origin_req_host} through the proxy "
                             f"{req.host}: the listener check would judge the proxy, not the verifier. Unset http_proxy "
                             f"for the agent, add the verifier's host to no_proxy, use https://, or allow plain http for "
                             f"a verifier you started yourself (--allow-insecure-http, ALLOW_INSECURE_HTTP=yes)")
        return self.do_open(_CheckedHTTPConnection if checked else http.client.HTTPConnection, req)


_OPENER = urllib.request.build_opener(_NoRedirect, _CheckedHTTPHandler)


def _post(url: str, payload: dict, timeout: int = 60, check_listener: bool = True) -> dict:
    """POST `payload` and read the JSON answer, at most MAX_ANSWER bytes of it (audit L-2). With `check_listener` a
    plain-http connection is used only if root or the agent's own user owns the socket that answers (audit L-1);
    attest() turns it off only when plain http is allowed (--allow-insecure-http, ALLOW_INSECURE_HTTP=yes)."""
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), method="POST",
                                 headers={"Content-Type": "application/json"})
    req.check_listener = check_listener
    try:
        with _OPENER.open(req, timeout=timeout) as resp:  # noqa: S310 - URL checked by verifier_url_problem()
            body = resp.read(MAX_ANSWER + 1)
        if len(body) > MAX_ANSWER:
            raise AgentError(f"verifier answer is larger than {MAX_ANSWER} bytes: refused unread")
        return strict_json_loads(body)
    except urllib.error.HTTPError as exc:  # keep the verifier's reason (review verifier-14/agent-8), cut (audit L-2)
        try:
            reason = json.loads(exc.read(MAX_ERROR_BODY)).get("error", "")
        except Exception:  # noqa: BLE001
            reason = ""
        kind = VerifierAway if exc.code == 429 or exc.code >= 500 else AgentError
        raise kind(f"verifier refused ({exc.code}): {_cut(str(reason or exc.reason))}") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise VerifierAway(f"verifier unreachable: {exc}") from exc
    except http.client.HTTPException as exc:       # as from a proxy in front of a verifier that starts anew
        raise VerifierAway(f"verifier broke off its answer: {_cut(repr(exc))}") from exc
    except ValueError as exc:  # not JSON, a key twice, a non-finite number, nested too deeply (audit VER-3, VER-4)
        raise AgentError(f"verifier answer is not usable JSON: {exc}") from exc


def check_result(signed: dict, session_id: str, pinned_key: str | None) -> str:
    """Return 'authenticated' (pinned verifier key), 'unauthenticated' (only self-consistent) - or raise.
    A result is only accepted for the session this agent opened (review agent-7). 'unauthenticated' is NEVER
    authoritative: anyone who can answer for the verifier can produce such a result (review verifier-4)."""
    from ..verifier.service import verify_result_signature

    if not isinstance(signed, dict) or not isinstance(signed.get("result"), dict):
        raise AgentError("verifier answer is not a signed result")
    if signed["result"].get("session_id") != session_id:
        raise AgentError("verifier result is for a different session")
    if pinned_key:
        if not verify_result_signature(signed, pinned_key):
            raise AgentError("result signature does not verify with the pinned VERIFIER_PUBLIC_KEY")
        return "authenticated"
    if not verify_result_signature(signed):
        raise AgentError("result signature is invalid")
    return "unauthenticated"


def check_result_shape(result: dict) -> None:
    """Refuse (before anything is saved or printed) a result that lacks, or has the wrong type for, anything that `tgos
    attest` prints (cli.cmd_attest, cli._print_checks), so a self-signed answer from whoever is on the path cannot crash
    the CLI, end up half-shown, or turn into exit code 1, 'not met', by a traceback (audit VER-4)."""
    def text(x) -> bool:
        return isinstance(x, str)

    try:
        verdict = result["verdicts"]["eac_linux_v2_platform_requirements"]
        ok = (text(verdict["state"]) and text(verdict["note"])
              and all(isinstance(ids, list) and all(text(i) for i in ids)
                      for ids in (verdict["failing"], verdict.get("unverified", []), verdict.get("not_evaluated", [])))
              and isinstance(result["checks"], list)
              and all(isinstance(c, dict) and all(text(c.get(k)) for k in ("id", "status", "title", "basis", "detail"))
                      for c in result["checks"])
              and text(result["verifier"]["name"]) and text(result["verifier"]["mode"])
              and text(result["platform"]["tpm_trust"]) and text(result["disclaimer"]))
    except (KeyError, TypeError):
        ok = False
    if not ok:
        raise AgentError("verifier result is malformed (verdict, checks, verifier, platform or disclaimer missing or "
                         "not text)")


def firmware_log_to_send(path: str | None = None) -> bytes:
    """The firmware's event log as the verifier gets it: without the data that names this PC, which no check reads
    (tcg.without_private_data: PCR 1 and 5 events, an image's device identifiers; E-379, D-181, TGOS-PRIV-1)."""
    path = path or collectors.EVENTLOG
    try:
        raw = Path(path).read_bytes()
    except OSError as exc:
        raise AgentError(f"cannot read the firmware's event log {path}: {exc.strerror or exc}") from exc
    try:
        return tcg.without_private_data(raw)
    except tcg.EventLogError as exc:
        raise AgentError(f"the firmware's event log {path} cannot be read ({exc}); nothing was sent") from exc


class Attester:
    """One verifier and the keys this PC uses with it, prepared once for one attestation, or for several in a row (tgos.session). Raises
    AgentError when the address or the key is refused; nothing has been sent then. Use close() when done: it removes the work directory.
    `timeout`: the seconds that the verifier may be silent before a request is given up. `stale`: the verifier refused the certificate of the
    maker's service (D-468), and a new Attester may have another one."""

    stale = False

    def __init__(self, verifier: str, pinned_key: str | None = None, allow_insecure_http: bool | None = None, timeout: int = 60):
        conf = _config()
        self.timeout = timeout
        self.verifier = verifier = verifier.rstrip("/")
        if allow_insecure_http is None:
            allow_insecure_http = conf.allow_insecure_http
        problem = verifier_url_problem(verifier, allow_insecure_http)
        if problem:
            raise AgentError(problem)
        self.check_listener = not allow_insecure_http
        self.pinned_key = check_pinned_key(pinned_key or conf.verifier_public_key)
        self._tmp = tempfile.TemporaryDirectory(prefix="tgos-attest-")
        try:
            self.w, self.since = Path(self._tmp.name), time.monotonic()
            self.ek_pub, self.ek_cert, self.ak_pub = prepare_keys(self.w, ak_home(verifier))   # one AK per verifier (D-182)
            self.chain = read_ek_chain(self.w)
        except BaseException:
            self.close()
            raise

    def close(self) -> None:
        self._tmp.cleanup()

    def attest(self, challenge: bytes | None = None, binding: bytes = b"") -> dict:
        """One attestation: the signed result plus unsigned agent annotations, as attest() returns it. Saves nothing. `binding` ties it to
        a player's connection (tgos.session), in place of a relying party's `challenge`."""
        w, verifier = self.w, self.verifier
        event_log = firmware_log_to_send()       # before anything is sent: a log it cannot read sends nothing (E-379)
        request = {"ek_public": b64(self.ek_pub), "ek_certificate": b64(self.ek_cert),
                   "ek_chain": [b64(c) for c in self.chain], "ak_public": b64(self.ak_pub)}
        if challenge:
            request["challenge"] = b64(challenge)
        if binding:
            request["session_binding"] = b64(binding)
        try:
            sess = _post(f"{verifier}/v1/sessions", request, timeout=self.timeout, check_listener=self.check_listener)
        except AgentError as exc:
            if self.ek_cert is None and (w / NO_ONLINE_CERT).exists():       # KI-203: say what is missing, and why
                raise type(exc)(f"{exc}. This TPM holds no certificate of its maker, and "
                                 f"{(w / NO_ONLINE_CERT).read_text()}") from exc
            raise
        if not isinstance(sess, dict) or "error" in sess:
            raise AgentError("verifier refused session: "
                             + _cut(str(sess.get("error")) if isinstance(sess, dict) else repr(sess)))
        if not isinstance(sess.get("session_id"), str) or not isinstance(sess.get("credential"), str):
            raise AgentError("verifier answer has no session_id/credential")
        said = sess.get("ek_certificate")
        if isinstance(said, dict) and said.get("ok") is False:
            stored = (w / STORED_CERT).exists()             # by the TPM: no other one will come
            self.stale = not stored and _refused_ek_certificate(self.ek_pub, self.ek_cert, self.since)
        try:
            cred = unb64(sess["credential"])
        except (binascii.Error, ValueError) as exc:
            raise AgentError(f"verifier credential is not base64: {exc}") from exc
        challenges = key_challenges(sess)
        secret = activate(w, cred)
        key_proof = None if challenges is None else prove_key_or_say_why(w, challenges)
        nonce = derive_nonce(sess["session_id"], secret, challenge or b"", binding)
        quoted_at = time.clock_gettime(time.CLOCK_BOOTTIME)
        msg, sig, pcrs = quote(w, nonce)
        ima_log = read_ima_log()  # right after the quote (review eventlog-1/policy-2: IMA boot_aggregate seal)
        pcr11_log = systemd_log.read()  # after the quote, PCR 11's records only (K-11, D-121; PCR 15's name the machine)
        mok = {}
        for name in ("MokListRT", "MokListXRT", "MokListTrustedRT", "SbatLevelRT"):
            p = Path(collectors.MOK_DIR) / name
            if p.exists():
                mok[name] = p.read_bytes()
        ev = Evidence(session_id=sess["session_id"], ek_public=self.ek_pub, ek_certificate=self.ek_cert, ak_public=self.ak_pub,
                      quote_message=msg, quote_signature=sig, quoted_pcrs=pcrs,
                      event_log=event_log, uefi_variables=mok,
                      runtime=runtime_to_dict(collectors.collect_runtime()),
                      agent={"name": "tgos-agent", "version": __version__, "time": int(time.time())}, ima_log=ima_log,
                      pcr11_log=pcr11_log, key_proof=key_proof)
        result = _post(f"{verifier}/v1/sessions/{sess['session_id']}/evidence", json.loads(ev.to_json()),
                       timeout=self.timeout, check_listener=self.check_listener)
        check = check_result(result, sess["session_id"], self.pinned_key)
        check_result_shape(result["result"])
        # Unsigned agent annotations (outside "result"): readers must re-verify with their own pinned key, never trust these.
        result["agent_check"] = check
        result["authenticated"] = check == "authenticated"
        result["boot_id"] = current_boot_id()      # agent-10: lets `tgos status` tell a result of an earlier boot
        result["verifier_url"] = verifier
        result["received_at"] = int(time.time())   # by this PC's clock: with issued_at it shows clocks that differ (KI-200)
        result["quoted_at"] = quoted_at
        from ..verifier.service import clock_note
        note = clock_note(result)
        if note:
            print(f"tgos attest: {note}", file=sys.stderr)
        data = _bounded_json(result, MAX_SAVED)
        if data is None:
            raise AgentError(f"verifier result is larger than {MAX_SAVED} bytes as saved: refused, nothing saved")
        return result


def attest(verifier: str, save: bool = True, pinned_key: str | None = None, challenge: bytes | None = None,
           allow_insecure_http: bool | None = None) -> dict:
    """Attest this machine to `verifier`. Returns the signed result plus unsigned agent annotations: agent_check
    ('authenticated' only with a pinned verifier key), authenticated (bool), boot_id, verifier_url.

    `allow_insecure_http` None = ALLOW_INSECURE_HTTP from /etc/tgos/attestation.conf. Plain http:// to a non-loopback
    verifier is refused unless allowed (review verifier-4/agent-7); to a loopback one, nothing is sent unless root or
    this user owns the socket that answers, or plain http is allowed (audit L-1, D-070). latest.json is written only for
    a result that passed check_result; an unauthenticated one is saved with authenticated=false and shown as such. A
    result larger than MAX_SAVED bytes as saved is refused, also with save=False (audit L-2)."""
    with contextlib.closing(Attester(verifier, pinned_key, allow_insecure_http)) as attester:
        result = attester.attest(challenge)
    if save:
        _save_latest(result, _bounded_json(result, MAX_SAVED), attester.pinned_key, _config().verifier_public_key)
    return result
