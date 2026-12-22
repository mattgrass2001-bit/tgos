"""E-473, D-218: TGOS's evidence as the files of tpm2-tools and OpenSSL (tools/evidence-files.py), and a check of them that uses
no code of TGOS (tools/check-evidence-files.py).

The bundles come from the genuine lab vectors (tests/vectors, VIRTUAL: swtpm in a lab VM, quoted with tpm2-tools), and one from
the real agent against a software TPM (tests/softpc.py). The checker's verdict is compared with what the files say, never with
TGOS's own verifier, so that it stays a second opinion."""
from __future__ import annotations

import base64
import hashlib
import importlib.util
import json
import re
import shutil
import struct
import subprocess
import sys
from pathlib import Path

import pytest

from tgos.eventlog import tcg
from tgos.evidence import FORMAT, QUOTE_PCRS

ROOT = Path(__file__).resolve().parents[1]
VEC = ROOT / "tests" / "vectors"
EXPORT = ROOT / "tools" / "evidence-files.py"
CHECK = ROOT / "tools" / "check-evidence-files.py"
VECTORS = [d.name for d in sorted(VEC.iterdir()) if (d / "quote.msg").exists() and (d / "checkquote.yaml").exists()]
MISSING = [t for t in ("tpm2_checkquote", "tpm2_eventlog", "tpm2_print", "openssl") if not shutil.which(t)]
needs_tools = pytest.mark.skipif(bool(MISSING), reason=f"not installed: {', '.join(MISSING)}")
UEFI = ("MokListRT", "MokListXRT", "MokListTrustedRT", "SbatLevelRT")


def load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


export = load(EXPORT, "evidence_files")
checker = load(CHECK, "check_evidence_files")


def b64(raw: bytes | None) -> str | None:
    return None if raw is None else base64.b64encode(raw).decode()


def quoted_pcrs(d: Path) -> dict[int, bytes]:
    text = (d / "checkquote.yaml").read_text().split("sig:")[0]
    return {int(p): bytes.fromhex(v) for p, v in re.findall(r"^\s+(\d+)\s*:\s*0x([0-9A-Fa-f]{64})\s*$", text, re.M)}


def bundle(name: str, *, private: bool = False) -> dict:
    """The evidence an agent would send for this vector: its event log without the data that names the PC (D-181), unless
    `private`."""
    d = VEC / name
    log = (d / "eventlog.bin").read_bytes()
    mok = d / "mok"
    return {"format": FORMAT, "session_id": "s-" + name, "ek_public": b64((d / "ek.pub").read_bytes()),
            "ek_certificate": b64((d / "ek-rsa-cert.der").read_bytes()), "ak_public": b64((d / "ak.pub").read_bytes()),
            "quote": {"message": b64((d / "quote.msg").read_bytes()), "signature": b64((d / "quote.sig").read_bytes()),
                      "pcrs": {"sha256": {str(p): v.hex() for p, v in quoted_pcrs(d).items()}}},
            "event_log": b64(log if private else tcg.without_private_data(log)), "ima_log": b64((d / "ima.bin").read_bytes()),
            "uefi_variables": {n: b64((mok / n).read_bytes()) for n in UEFI if (mok / n).is_file()},
            "runtime": {"kernel_release": (d / "runtime.txt").read_text().splitlines()[0]}, "agent": {"name": "tgos-agent"}}


def nonce(name: str) -> str:
    return (VEC / name / "nonce.bin").read_bytes().hex()


def write(tmp_path: Path, body: dict, folder: str = "files") -> tuple[int, Path, str]:
    src = tmp_path / f"{folder}.json"
    src.write_text(json.dumps(body))
    out = tmp_path / folder
    r = subprocess.run([sys.executable, "-I", str(EXPORT), str(src), str(out)], capture_output=True, text=True, timeout=120)
    return r.returncode, out, r.stdout + r.stderr


def check(folder: Path, *argv: str) -> tuple[int, str]:
    r = subprocess.run([sys.executable, "-I", str(CHECK), str(folder), *argv], capture_output=True, text=True, timeout=300)
    return r.returncode, r.stdout + r.stderr


def lines(out: str) -> dict[str, str]:
    """what -> PASS|FAIL|SKIP|NOTE."""
    return {m.group(2): m.group(1) for m in re.finditer(r"^(PASS|FAIL|SKIP|NOTE) +([^:]+):", out, re.M)}


# --- the files are the ones tpm2-tools writes ------------------------------------------------------------------------------
@pytest.mark.parametrize("name", VECTORS)
def test_the_files_are_byte_for_byte_what_tpm2_tools_wrote(tmp_path, name):
    rc, out, text = write(tmp_path, bundle(name))
    assert rc == 0, text
    d = VEC / name
    for mine, theirs in (("ak.pub", "ak.pub"), ("ek.pub", "ek.pub"), ("quote.msg", "quote.msg"), ("quote.sig", "quote.sig"),
                         ("quote.pcrs", "quote.pcrs"), ("ima.bin", "ima.bin"), ("ek.der", "ek-rsa-cert.der")):
        assert (out / mine).read_bytes() == (d / theirs).read_bytes(), mine
    sums = dict(reversed(line.split("  ", 1)) for line in (out / "SHA256SUMS").read_text().splitlines())
    assert all(hashlib.sha256((out / f).read_bytes()).hexdigest() == h for f, h in sums.items())
    assert "quote.pcrs" in sums and "attester.json" in sums and (out / "README.txt").exists()


def test_the_pcr_file_has_tpm2_tools_layout():
    values = {p: bytes([p]) * 32 for p in QUOTE_PCRS}
    raw = export.serialized_pcrs(values)
    assert len(raw) == 4 + 16 * 8 + 4 + 2 * (4 + 8 * 66) == 1200
    assert struct.unpack_from("<IHB", raw, 0) == (1, 0x000B, 3) and raw[7:11] == b"\xff\xff\x00\x00"
    assert struct.unpack_from("<II", raw, 132) == (2, 8)
    assert raw[140:142] == b"\x20\x00" and raw[142:174] == bytes(32)


@pytest.mark.parametrize("change, words", [
    (lambda b: b["quote"]["pcrs"]["sha256"].pop("15"), "exactly the sha256 values"),
    (lambda b: b["quote"]["pcrs"].__setitem__("sha1", {"0": "00" * 20}), "exactly the sha256 values"),
    (lambda b: b["quote"]["pcrs"]["sha256"].__setitem__("3", "00" * 31), "exactly the sha256 values"),
    (lambda b: b["uefi_variables"].__setitem__("../../etc/passwd", "AA=="), "names the agent never sends"),
    (lambda b: b["uefi_variables"].__setitem__("db", "AA=="), "names the agent never sends"),
    (lambda b: b["quote"].__setitem__("message", b64(b"\xff\x54\x43\x47\x80\x17" + bytes(40))), "not a TPM quote"),
    (lambda b: b["quote"].__setitem__("message", b64(b"\x01\x02")), "not a TPMS_ATTEST"),
    (lambda b: b.__setitem__("ak_public", b64(b"\x00\x09short")), "ak_public is not a TPM2B_PUBLIC"),
    (lambda b: b.__setitem__("format", "tgos-evidence/2"), "unsupported evidence format"),
    (lambda b: b.__setitem__("ima_log", "not base64!"), "not a valid tgos-evidence/1 bundle"),
])
def test_a_bundle_that_is_not_the_agents_kind_writes_nothing(tmp_path, change, words):
    body = bundle("tgos-0.1.8-protected")
    change(body)
    rc, out, text = write(tmp_path, body)
    assert rc == 1 and words in text and not out.exists(), text


def test_a_quote_over_other_pcrs_is_refused(tmp_path):
    body = bundle("tgos-0.1.8-protected")
    msg = bytearray(base64.b64decode(body["quote"]["message"]))
    at = msg.index(b"\x00\x0b\x03\xff\xff\x00")          # TPMS_PCR_SELECTION of PCR 0-15
    msg[at + 5] = 0x01                                  # + PCR 16
    body["quote"]["message"] = b64(bytes(msg))
    rc, out, text = write(tmp_path, body)
    assert rc == 1 and "not sha256 PCRs 0-15" in text


def test_nothing_is_overwritten(tmp_path):
    (tmp_path / "files").mkdir()
    (tmp_path / "files" / "keep").write_text("mine")
    rc, _, text = write(tmp_path, bundle("tgos-0.1.8-protected"))
    assert rc == 1 and "exists" in text and (tmp_path / "files" / "keep").read_text() == "mine"
    (tmp_path / "link").symlink_to(tmp_path / "elsewhere")
    rc, _, text = write(tmp_path, bundle("tgos-0.1.8-protected"), "link")
    assert rc == 1 and not (tmp_path / "elsewhere").exists()


def test_the_checker_uses_no_code_of_tgos():
    text = CHECK.read_text()
    assert not re.search(r"^\s*(from|import)\s+tgos", text, re.M) and "src/tgos\"" not in text and "sys.path" not in text


# --- tpm2-tools and OpenSSL check them -------------------------------------------------------------------------------------
@needs_tools
@pytest.mark.parametrize("name", VECTORS)
def test_a_genuine_bundle_passes_every_check(tmp_path, name):
    rc, out, text = write(tmp_path, bundle(name))
    assert rc == 0, text
    rc, text = check(out, "--nonce", nonce(name))
    seen = lines(text)
    assert rc == 0, text
    for what in ("SHA256SUMS", "attestation key", "qualified signer", "quote", "firmware log", "IMA list", "boot_aggregate",
                 "PCR 11 records", "EK certificate's key", "EK certificate's chain"):
        assert seen.get(what) == ("SKIP" if what in ("PCR 11 records", "EK certificate's chain") else "PASS"), (what, text)


@needs_tools
@pytest.mark.parametrize("name", VECTORS)
def test_openssl_and_tgos_agree_on_each_ek_certificates_chain(tmp_path, name):
    """The lab's swtpm CA in tests/vectors issued the EK certificates of every vector but the two of 0.1.8, which came from
    another lab TPM's CA. TGOS's own chain check (tpm/ekcert.py) says the same."""
    from tgos.tpm import ekcert, structures as s
    import test_ek_and_credential as lab
    d = VEC / name
    ours = ekcert.validate_ek_certificate((d / "ek-rsa-cert.der").read_bytes(), s.parse_public((d / "ek.pub").read_bytes()),
                                          lab.lab_store()).trust
    rc, out, _ = write(tmp_path, bundle(name))
    rc, text = check(out, "--nonce", nonce(name), "--ek-roots", str(VEC / "lab-swtpm-ca-root.pem"),
                     "--ek-intermediates", str(VEC / "lab-swtpm-ca-issuer.pem"))
    theirs = lines(text)["EK certificate's chain"]
    assert (ours, theirs) == (("untrusted", "FAIL") if name.startswith("tgos-0.1.8-") else ("virtual", "PASS")), text


@needs_tools
@pytest.mark.parametrize("name", VECTORS)
def test_the_log_without_private_data_replays_as_the_whole_log_in_tpm2_tools(name):
    """D-181's log keeps every digest, so another verifier's replay gives the same PCRs as the firmware's own log."""
    raw = (VEC / name / "eventlog.bin").read_bytes()
    replays = []
    for blob in (raw, tcg.without_private_data(raw)):
        r = subprocess.run(["tpm2_eventlog", "/dev/stdin"], input=blob, capture_output=True, timeout=60)
        assert r.returncode == 0, r.stderr
        replays.append(checker.sha256_pcrs(r.stdout.decode()))
    assert replays[0] == replays[1] and replays[0]
    assert replays[0] == {p: v for p, v in tcg.parse(raw).replay("sha256").items() if p in replays[0]}


NAME = "tgos-0.1.8-protected"


def changed(tmp_path, change) -> tuple[int, dict, str]:
    body = bundle(NAME)
    change(body)
    rc, out, text = write(tmp_path, body)
    assert rc == 0, text
    rc, text = check(out, "--nonce", nonce(NAME))
    return rc, lines(text), text


def flip(b64text: str, at: int) -> str:
    raw = bytearray(base64.b64decode(b64text))
    raw[at] ^= 1
    return b64(bytes(raw))


def first_digest(b64text: str) -> int:
    """Offset of the SHA-256 digest of the first event after the Spec ID event (a SHA-1 digest may come before it)."""
    raw = base64.b64decode(b64text)
    pos = 32 + struct.unpack_from("<I", raw, 28)[0] + 12
    while struct.unpack_from("<H", raw, pos)[0] != 0x000B:
        pos += 2 + {0x0004: 20, 0x000C: 48, 0x000D: 64}[struct.unpack_from("<H", raw, pos)[0]]
    return pos + 2


def ima_entry_at(raw: bytes, k: int) -> int:
    pos = 0
    for _ in range(k):
        nlen = struct.unpack_from("<I", raw, pos + 24)[0]
        pos += 28 + nlen + 4 + struct.unpack_from("<I", raw, pos + 28 + nlen)[0]
    return pos


def ima_rewritten(b64text: str, k: int) -> str:
    """Entry k with one byte of its data changed and its SHA-1 made to fit: a list that is consistent in itself."""
    raw = bytearray(base64.b64decode(b64text))
    pos = ima_entry_at(raw, k)
    nlen = struct.unpack_from("<I", raw, pos + 24)[0]
    start = pos + 28 + nlen + 4
    end = start + struct.unpack_from("<I", raw, pos + 28 + nlen)[0]
    raw[end - 2] ^= 1
    raw[pos + 4:pos + 24] = hashlib.sha1(bytes(raw[start:end])).digest()
    return b64(bytes(raw))


@needs_tools
@pytest.mark.parametrize("change, what", [
    (lambda b: b["quote"]["pcrs"]["sha256"].__setitem__("7", "00" * 32), "quote"),
    (lambda b: b["quote"].__setitem__("signature", flip(b["quote"]["signature"], 40)), "quote"),
    (lambda b: b["quote"].__setitem__("message", flip(b["quote"]["message"], 60)), "quote"),
    (lambda b: b.__setitem__("event_log", flip(b["event_log"], first_digest(b["event_log"]) + 5)), "firmware log"),
    (lambda b: b.__setitem__("ima_log", ima_rewritten(b["ima_log"], 3)), "IMA list"),
    (lambda b: b.__setitem__("ima_log", flip(b["ima_log"], 100)), "IMA list"),
    (lambda b: b.__setitem__("ak_public", b["ek_public"]), "attestation key"),
    (lambda b: b.__setitem__("ek_public", bundle("fc45-generic")["ek_public"]), "qualified signer"),
    (lambda b: b.__setitem__("ek_certificate", bundle("fc45-generic")["ek_certificate"]), "EK certificate's key"),
    (lambda b: b.__setitem__("pcr11_log", {"records": [{"sha256": hashlib.sha256(b"enter-initrd").hexdigest(),
                                                       "string": "enter-initrd"}]}), "PCR 11 records"),
])
def test_a_changed_bundle_fails_where_it_was_changed(tmp_path, change, what):
    rc, seen, text = changed(tmp_path, change)
    assert rc == 1 and seen.get(what) == "FAIL", text


@needs_tools
def test_a_wrong_nonce_fails_the_quote(tmp_path):
    rc, out, _ = write(tmp_path, bundle(NAME))
    rc, text = check(out, "--nonce", "00" + nonce(NAME)[2:])
    assert rc == 1 and lines(text)["quote"] == "FAIL", text


@needs_tools
def test_entries_after_the_quote_are_not_bound_but_do_not_fail(tmp_path):
    def more(b):
        raw = base64.b64decode(b["ima_log"])
        b["ima_log"] = b64(raw + raw[ima_entry_at(raw, 5):ima_entry_at(raw, 6)])
    rc, seen, text = changed(tmp_path, more)
    n = len(checker.ima_entries(base64.b64decode(bundle(NAME)["ima_log"])))
    assert rc == 0 and f"its first {n} of {n + 1} entries" in text, text


@needs_tools
def test_a_file_changed_after_writing_fails_its_sum(tmp_path):
    rc, out, _ = write(tmp_path, bundle(NAME))
    (out / "attester.json").write_text('{"runtime": {"lockdown": "integrity"}}\n')
    rc, text = check(out, "--nonce", nonce(NAME))
    assert rc == 1 and lines(text)["SHA256SUMS"] == "FAIL" and lines(text)["quote"] == "PASS", text


@needs_tools
def test_stored_evidence_without_its_nonce_says_freshness_is_not_checked(tmp_path):
    rc, out, _ = write(tmp_path, bundle(NAME))
    rc, text = check(out, "--nonce-unknown")
    assert rc == 3 and lines(text)["freshness"] == "NOTE" and "FAIL" not in lines(text).values(), text


@needs_tools
def test_the_records_of_pcr11_replay_when_they_fit(tmp_path):
    words = ["enter-initrd", "tgos-posture:v2;x", "leave-initrd"]
    value = bytes(32)
    for w in words:
        value = hashlib.sha256(value + hashlib.sha256(w.encode()).digest()).digest()
    assert value != quoted_pcrs(VEC / NAME)[11]        # the vector's PCR 11 is zero: these records must fail there
    rc, seen, _ = changed(tmp_path, lambda b: b.__setitem__("pcr11_log", {"records": []}))
    assert rc == 0 and seen["PCR 11 records"] == "PASS"


@needs_tools
def test_the_real_agent_and_a_software_tpm(tmp_path):
    """The bundle that the real agent sends (tests/softpc.py: swtpm, the vector's firmware and IMA extended into it) passes
    with tpm2-tools: its quote, the log without private data, IMA and PCR 11's records."""
    sys.path.insert(0, str(ROOT / "tests"))
    import softpc
    if softpc.missing_programs():
        pytest.skip(f"not installed: {', '.join(softpc.missing_programs())}")
    import test_edge_attestation as edge
    maker = softpc.Maker(tmp_path / "ca")
    verifier = softpc.SoftVerifier(tmp_path / "verifier", maker).start()
    net = edge.Network(verifier.url)
    pc = softpc.SoftPC(tmp_path / "pc", maker).power_on()
    try:
        r = pc.attest(net.url, verifier.key, "--allow-insecure-http")
        assert edge.state(r) == "met_on_virtual_tpm", r.stdout + r.stderr
        body = next(json.loads(b) for p, b in net.seen if p.endswith("/evidence"))
        rc, out, text = write(tmp_path, body)
        assert rc == 0, text
        att = subprocess.run(["tpm2_print", "-t", "TPMS_ATTEST", str(out / "quote.msg")], capture_output=True, text=True)
        extra = re.search(r"^extraData: ([0-9a-f]+)$", att.stdout, re.M).group(1)
        rc, text = check(out, "--nonce", extra, "--ek-roots", str(maker.root), "--ek-intermediates", str(maker.issuer))
        seen = lines(text)
        assert rc == 0, text
        assert all(seen[w] == "PASS" for w in ("quote", "firmware log", "IMA list", "boot_aggregate", "qualified signer",
                                                 "EK certificate's chain")), text
        assert seen["PCR 11 records"] in ("PASS", "SKIP"), text
        assert base64.b64decode(body["event_log"]) == tcg.without_private_data((VEC / pc.vector / "eventlog.bin").read_bytes())
    finally:
        pc.power_off()
        net.server.shutdown()
        net.server.server_close()
        verifier.kill()



@needs_tools
@pytest.mark.parametrize("etype", sorted(set(tcg.EVENT_NAMES) - tcg.DATA_KEPT), ids=lambda t: tcg.EVENT_NAMES[t])
@pytest.mark.parametrize("pcr", [1, 5])
def test_tpm2_tools_reads_the_sent_log_whatever_event_was_withheld(pcr, etype):
    """E-473: tpm2_eventlog refused a whole log sent without private data (D-181) when a boot variable, a firmware blob, an
    image load event or an H-CRTM event in it had no data. A withheld event now keeps an empty header of its type."""
    raw = (VEC / NAME / "eventlog.bin").read_bytes()
    data = tcg.HCRTM_TEXT if etype == tcg.EV_EFI_HCRTM_EVENT else b"\x01" * 120
    sent = tcg.without_private_data(_with_event(raw, pcr, etype, data))
    r = subprocess.run(["tpm2_eventlog", "/dev/stdin"], input=sent, capture_output=True, timeout=60)
    assert r.returncode == 0, r.stderr.decode()
    assert b"\x01" * 16 not in sent


def _with_event(raw: bytes, pcr: int, etype: int, data: bytes) -> bytes:
    """The vector's log with one more event in both of its banks (test_ima_seal builds them the same way)."""
    sys.path.insert(0, str(ROOT / "tests"))
    import test_ima_seal as seal
    return raw + seal.tcg_event(pcr, etype, data)


# --- what the first planted-fault run missed (evidence/attestation/e473/planted-faults-run1.txt) ------------------------------
@pytest.mark.parametrize("etype", [tcg.EV_EFI_VARIABLE_BOOT, tcg.EV_EFI_VARIABLE_BOOT2])
def test_a_withheld_variable_is_an_empty_variable_data(etype):
    """tpm2-tools 5.6 parses only EV_EFI_VARIABLE_BOOT's data, but BOOT2 has the same UEFI_VARIABLE_DATA (TCG PFP)."""
    from tgos.eventlog import uefi
    sys.path.insert(0, str(ROOT / "tests"))
    import test_ima_seal as seal
    raw = (VEC / NAME / "eventlog.bin").read_bytes() + seal.tcg_event(1, etype, b"\x01" * 120)
    ev = tcg.parse(tcg.without_private_data(raw)).events[-1]
    var = uefi.parse_variable_data(ev.data)
    assert ev.type == etype and ev.data == bytes(32) and var.name == "" and var.data == b""


def test_write_never_writes_into_a_folder_that_is_there(tmp_path):
    (tmp_path / "there").mkdir()
    with pytest.raises(FileExistsError):
        export.write(tmp_path / "there", {"ak.pub": b"x"})
    assert not (tmp_path / "there" / "ak.pub").exists()


def test_a_bundle_with_a_key_twice_is_refused_as_the_verifier_refuses_it(tmp_path):
    text = json.dumps(bundle(NAME))
    src = tmp_path / "twice.json"
    src.write_text(text[:-1] + ', "session_id": "other"}')
    r = subprocess.run([sys.executable, "-I", str(EXPORT), str(src), str(tmp_path / "out")], capture_output=True, text=True)
    assert r.returncode == 1 and "not a valid tgos-evidence/1 bundle" in r.stderr and not (tmp_path / "out").exists()


def with_attributes(b64text: str, set_bits: int = 0, clear_bits: int = 0) -> str:
    raw = bytearray(base64.b64decode(b64text))
    attrs = (struct.unpack_from(">I", raw, 6)[0] | set_bits) & ~clear_bits
    struct.pack_into(">I", raw, 6, attrs)
    return b64(bytes(raw))


@needs_tools
@pytest.mark.parametrize("set_bits, clear_bits", [(0x20000, 0), (0, 0x10000)], ids=["may-decrypt", "unrestricted"])
def test_an_attestation_key_that_could_sign_anything_fails(tmp_path, set_bits, clear_bits):
    """An unrestricted key, or one that also decrypts, could sign a message that only looks like a TPM's quote."""
    rc, seen, text = changed(tmp_path, lambda b: b.__setitem__("ak_public", with_attributes(b["ak_public"], set_bits, clear_bits)))
    assert rc == 1 and seen["attestation key"] == "FAIL", text


def fake_tools(tmp_path: Path, failing: str) -> dict:
    """PATH with a `failing` that runs the real program and then exits 1, keeping what it printed."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    real = shutil.which(failing)
    (bin_dir / failing).write_text(f"#!/bin/sh\n{real} \"$@\"\nexit 1\n")
    (bin_dir / failing).chmod(0o755)
    import os
    return {**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}"}


@needs_tools
@pytest.mark.parametrize("tool, what", [("tpm2_checkquote", "quote"), ("tpm2_eventlog", "firmware log")])
def test_a_tool_that_fails_after_printing_fails_its_check(tmp_path, tool, what):
    rc, out, _ = write(tmp_path, bundle(NAME))
    r = subprocess.run([sys.executable, "-I", str(CHECK), str(out), "--nonce", nonce(NAME)], capture_output=True, text=True,
                       env=fake_tools(tmp_path, tool), timeout=300)
    assert r.returncode == 1 and lines(r.stdout)[what] == "FAIL", r.stdout


def without_pcr(b64text: str, pcr: int) -> str:
    sys.path.insert(0, str(ROOT / "tests"))
    import test_ima_seal as seal
    raw = base64.b64decode(b64text)
    keep = [raw[start:end] for _i, start, end in seal.records(raw) if struct.unpack_from("<I", raw, start)[0] != pcr]
    return b64(raw[:32 + struct.unpack_from("<I", raw, 28)[0]] + b"".join(keep))


@needs_tools
def test_a_log_that_never_extends_a_quoted_pcr_fails(tmp_path):
    """The log must explain PCR 14 too (shim's MOK lists); a PCR it never extends is compared as zero."""
    rc, seen, text = changed(tmp_path, lambda b: b.__setitem__("event_log", without_pcr(b["event_log"], 14)))
    assert rc == 1 and seen["firmware log"] == "FAIL" and "PCR 14" in text, text


@needs_tools
def test_an_ima_entry_whose_sha1_does_not_fit_its_data_fails(tmp_path):
    def wrong_sha1(b):
        raw = bytearray(base64.b64decode(b["ima_log"]))
        raw[ima_entry_at(raw, 3) + 4] ^= 1
        b["ima_log"] = b64(bytes(raw))
    rc, seen, text = changed(tmp_path, wrong_sha1)
    assert rc == 1 and seen["IMA list"] == "FAIL" and "SHA-1" in text, text


def ima_entry(name: bytes, digest: bytes, *, violation: bool = False) -> bytes:
    data = b"".join(struct.pack("<I", len(f)) + f for f in (b"sha256:\0" + digest, name + b"\0"))
    template = b"ima-ng"
    sha1 = bytes(20) if violation else hashlib.sha1(data).digest()
    return struct.pack("<I", 10) + sha1 + struct.pack("<I", len(template)) + template + struct.pack("<I", len(data)) + data


def ima_check(tmp_path, entries: list[bytes], quoted: dict[int, bytes], capsys) -> str:
    (tmp_path / "ima.bin").write_bytes(b"".join(entries))
    report = checker.Report()
    checker.check_ima(tmp_path, quoted, report)
    return capsys.readouterr().out


def pcr10(entries: list[bytes]) -> bytes:
    value = bytes(32)
    for pcr, digest, _t, data in checker.ima_entries(b"".join(entries)):
        value = hashlib.sha256(value + (b"\xff" * 32 if digest == bytes(20) else hashlib.sha256(data).digest())).digest()
    return value


def test_an_ima_violation_is_extended_as_all_ones(tmp_path, capsys):
    pcrs = {p: bytes([p]) * 32 for p in range(10)}
    entries = [ima_entry(b"boot_aggregate", hashlib.sha256(b"".join(pcrs[p] for p in range(10))).digest()),
               ima_entry(b"/usr/bin/x", b"\x02" * 32, violation=True)]
    expected = hashlib.sha256(hashlib.sha256(bytes(32) + hashlib.sha256(checker.ima_entries(entries[0])[0][3]).digest()).digest()
                              + b"\xff" * 32).digest()
    assert pcr10(entries) == expected
    out = ima_check(tmp_path, entries, {**pcrs, 10: expected}, capsys)
    assert "PASS IMA list: its first 2 of 2" in out and "PASS boot_aggregate" in out, out


def test_a_boot_aggregate_of_other_pcrs_fails(tmp_path, capsys):
    pcrs = {p: bytes([p]) * 32 for p in range(10)}
    entries = [ima_entry(b"boot_aggregate", hashlib.sha256(b"other").digest())]
    out = ima_check(tmp_path, entries, {**pcrs, 10: pcr10(entries)}, capsys)
    assert "PASS IMA list" in out and "FAIL boot_aggregate" in out, out


def test_a_pcr11_record_whose_word_does_not_hash_to_it_fails(tmp_path, capsys):
    digest = hashlib.sha256(b"enter-initrd").digest()
    (tmp_path / "pcr11.json").write_text(json.dumps({"records": [{"sha256": digest.hex(), "string": "leave-initrd"}]}))
    report = checker.Report()
    checker.check_pcr11(tmp_path, {11: hashlib.sha256(bytes(32) + digest).digest()}, report)
    out = capsys.readouterr().out
    assert report.failed and "does not hash to its sha256" in out, out
