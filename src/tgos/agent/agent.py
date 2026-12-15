"""TGOS attestation agent (attester side). Runs as root on the machine being attested.

It never decides anything: it gathers TPM-signed evidence plus the logs needed to interpret it, and hands them
to an independent verifier. TPM operations use tpm2-tools (the standard, packaged implementation).
"""
from __future__ import annotations

import binascii
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

import yaml

from .. import __version__
from ..eventlog import ima
from ..evidence import (QUOTE_BANK, QUOTE_PCRS, Evidence, b64, derive_nonce, runtime_to_dict, strict_b64decode,
                        strict_json_loads, unb64, verifier_url_problem)
from ..status import collectors

STATE = Path(os.environ.get("TGOS_STATE", "/var/lib/tgos"))
EK_CERT_NV_RSA = "0x01c00002"
EK_CERT_NV_ECC = "0x01c0000a"


class AgentError(RuntimeError):
    pass


def _run(args: list[str], cwd: Path, input_: bytes | None = None) -> bytes:
    env = dict(os.environ, TPM2TOOLS_TCTI=os.environ.get("TPM2TOOLS_TCTI", "device:/dev/tpmrm0"))
    try:
        p = subprocess.run(args, cwd=cwd, input=input_, capture_output=True, env=env, timeout=120)
    except subprocess.TimeoutExpired:   # not an OSError: it used to end `tgos attest` with exit code 1 (audit VER-4)
        raise AgentError(f"{args[0]} did not finish within 120 s") from None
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
    length - never strip bytes, a genuine certificate may end in 0xFF (review agent-2/verifier-8)."""
    if len(raw) < 4 or raw[0] != 0x30:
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
    return raw[:total] if total <= len(raw) else None


def _online_ek_certificate(w: Path) -> bytes | None:
    """fTPMs (AMD, some Intel PTT) often keep the EK certificate on the vendor's service instead of in NV.
    tpm2_getekcertificate derives the lookup key from the EK public key (the same thing Windows does).
    Disable with ONLINE_EK_CERT=no in /etc/tgos/attestation.conf if contacting the vendor is unwanted."""
    if _config().get("ONLINE_EK_CERT", "yes").lower() in ("no", "0", "false"):
        return None
    try:
        _run(["tpm2_getekcertificate", "-u", "ek.pub", "-o", "ek-online.crt"], w)
    except AgentError:
        return None
    raw = (w / "ek-online.crt").read_bytes()
    if raw.startswith(b"-----BEGIN"):
        from cryptography.hazmat.primitives.serialization import Encoding

        from ..tpm.ekcert import load_certificate
        try:
            return load_certificate(raw, pem=True).public_bytes(Encoding.DER)
        except ValueError as exc:
            # As for a service that does not answer: attest without it, and the verifier says what is missing.
            print(f"tgos attest: the EK certificate from the TPM vendor's service could not be read ({exc}); "
                  "attesting without it", file=sys.stderr)
            return None
    return _first_der(raw)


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


def prepare_keys(w: Path) -> tuple[bytes, bytes | None, bytes]:
    """Recreate the EK (deterministic from the TPM's endorsement seed) and load or create the AK."""
    _run(["tpm2_createek", "-c", "ek.ctx", "-G", "rsa", "-u", "ek.pub"], w)
    cert = None
    try:
        _run(["tpm2_nvread", EK_CERT_NV_RSA, "-o", "ek.crt"], w)
        cert = _first_der((w / "ek.crt").read_bytes())
    except AgentError:
        cert = None
    if cert is None:
        cert = _online_ek_certificate(w)
    STATE.mkdir(parents=True, exist_ok=True, mode=0o700)
    akpub, akpriv = STATE / "ak.pub", STATE / "ak.priv"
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
    return (w / "ek.pub").read_bytes(), cert, (w / "ak.pub").read_bytes()


def activate(w: Path, credential_file: bytes) -> bytes:
    (w / "cred.blob").write_bytes(credential_file)
    _policy_session(w)
    try:
        _run(["tpm2_activatecredential", "-c", "ak.ctx", "-C", "ek.ctx", "-i", "cred.blob", "-o", "secret.bin",
              "-P", "session:s.ctx"], w)
    finally:
        _run(["tpm2_flushcontext", "s.ctx"], w)
    return (w / "secret.bin").read_bytes()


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


CONFIG = Path(os.environ.get("TGOS_ATTESTATION_CONF", "/etc/tgos/attestation.conf"))
TRUE_WORDS = ("1", "yes", "true", "on")


def _config() -> dict[str, str]:
    """KEY=VALUE lines from /etc/tgos/attestation.conf (VERIFIER_URL, VERIFIER_PUBLIC_KEY, ALLOW_INSECURE_HTTP,
    ONLINE_EK_CERT)."""
    out = {}
    try:
        for line in CONFIG.read_text().splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                out[k.strip()] = v.strip().strip('"')
    except OSError:
        pass
    return out


def latest_path() -> Path:
    """Where `tgos attest` keeps the last result (STATE follows TGOS_STATE; default /var/lib/tgos)."""
    return Path(os.path.join(str(STATE), "attestation", "latest.json"))


def current_boot_id() -> str | None:
    try:
        return Path("/proc/sys/kernel/random/boot_id").read_text().strip() or None
    except OSError:
        return None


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


_OPENER = urllib.request.build_opener(_NoRedirect)


def _post(url: str, payload: dict, timeout: int = 60) -> dict:
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), method="POST",
                                 headers={"Content-Type": "application/json"})
    try:
        with _OPENER.open(req, timeout=timeout) as resp:  # noqa: S310 - URL checked by verifier_url_problem()
            return strict_json_loads(resp.read())
    except urllib.error.HTTPError as exc:  # keep the verifier's reason (review verifier-14/agent-8)
        try:
            reason = json.loads(exc.read()).get("error", "")
        except Exception:  # noqa: BLE001
            reason = ""
        raise AgentError(f"verifier refused ({exc.code}): {reason or exc.reason}") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise AgentError(f"verifier unreachable: {exc}") from exc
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
              and isinstance(verdict["failing"], list) and all(text(f) for f in verdict["failing"])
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


def attest(verifier: str, save: bool = True, pinned_key: str | None = None, challenge: bytes | None = None,
           allow_insecure_http: bool | None = None) -> dict:
    """Attest this machine to `verifier`. Returns the signed result plus unsigned agent annotations: agent_check
    ('authenticated' only with a pinned verifier key), authenticated (bool), boot_id, verifier_url.

    `allow_insecure_http` None = ALLOW_INSECURE_HTTP from /etc/tgos/attestation.conf. Plain http:// to a non-loopback
    verifier is refused unless allowed (review verifier-4/agent-7). latest.json is written only for a result that
    passed check_result; an unauthenticated one is saved with authenticated=false and shown as such."""
    conf = _config()
    verifier = verifier.rstrip("/")
    if allow_insecure_http is None:
        allow_insecure_http = conf.get("ALLOW_INSECURE_HTTP", "").lower() in TRUE_WORDS
    problem = verifier_url_problem(verifier, allow_insecure_http)
    if problem:
        raise AgentError(problem)
    pinned_key = check_pinned_key(pinned_key or conf.get("VERIFIER_PUBLIC_KEY") or None)
    with tempfile.TemporaryDirectory(prefix="tgos-attest-") as tmp:
        w = Path(tmp)
        ek_pub, ek_cert, ak_pub = prepare_keys(w)
        chain = read_ek_chain(w)
        request = {"ek_public": b64(ek_pub), "ek_certificate": b64(ek_cert),
                   "ek_chain": [b64(c) for c in chain], "ak_public": b64(ak_pub)}
        if challenge:
            request["challenge"] = b64(challenge)
        sess = _post(f"{verifier}/v1/sessions", request)
        if not isinstance(sess, dict) or "error" in sess:
            raise AgentError(f"verifier refused session: {sess.get('error') if isinstance(sess, dict) else sess!r}")
        if not isinstance(sess.get("session_id"), str) or not isinstance(sess.get("credential"), str):
            raise AgentError("verifier answer has no session_id/credential")
        try:
            cred = unb64(sess["credential"])
        except (binascii.Error, ValueError) as exc:
            raise AgentError(f"verifier credential is not base64: {exc}") from exc
        secret = activate(w, cred)
        nonce = derive_nonce(sess["session_id"], secret, challenge or b"")
        msg, sig, pcrs = quote(w, nonce)
        ima_log = read_ima_log()  # right after the quote (review eventlog-1/policy-2: IMA boot_aggregate seal)
        mok = {}
        for name in ("MokListRT", "MokListXRT", "MokListTrustedRT", "SbatLevelRT"):
            p = Path(collectors.MOK_DIR) / name
            if p.exists():
                mok[name] = p.read_bytes()
        ev = Evidence(session_id=sess["session_id"], ek_public=ek_pub, ek_certificate=ek_cert, ak_public=ak_pub,
                      quote_message=msg, quote_signature=sig, quoted_pcrs=pcrs,
                      event_log=Path(collectors.EVENTLOG).read_bytes(), uefi_variables=mok,
                      runtime=runtime_to_dict(collectors.collect_runtime()),
                      agent={"name": "tgos-agent", "version": __version__, "time": int(time.time())}, ima_log=ima_log)
        result = _post(f"{verifier}/v1/sessions/{sess['session_id']}/evidence", json.loads(ev.to_json()))
    check = check_result(result, sess["session_id"], pinned_key)
    check_result_shape(result["result"])
    # Unsigned agent annotations (outside "result"): readers must re-verify with their own pinned key, never trust these.
    result["agent_check"] = check
    result["authenticated"] = check == "authenticated"
    result["boot_id"] = current_boot_id()      # agent-10: lets `tgos status` tell a result of an earlier boot
    result["verifier_url"] = verifier
    if save:
        latest = latest_path()
        latest.parent.mkdir(parents=True, exist_ok=True)
        _write_atomic(latest, json.dumps(result, indent=2).encode(), 0o644)
    return result
