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
    (lambda b: b["quote"].__setitem__("message", b64(b"\xff\x54\x43\x47\x80\x17" + bytes(33))), "not a TPM quote"),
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
    uki = name == "fc45-uki"            # its stub and systemd extended PCR 11, and the vector has no records of systemd's
    assert rc == (1 if uki else 0), text
    for what in ("SHA256SUMS", "attestation key", "qualified signer", "quote", "firmware log", "firmware event data", "IMA list",
                 "boot_aggregate", "PCR 11 records", "EK certificate's key", "EK certificate's chain"):
        want = "SKIP" if what == "EK certificate's chain" else "FAIL" if (uki and what == "PCR 11 records") else "PASS"
        assert seen.get(what) == want, (what, text)
    bound = int(re.search(r"^PASS firmware event data: the data of (\d+) events", text, re.M).group(1))
    assert bound >= 10, text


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
        assert seen["PCR 11 records"] == "PASS", text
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
    report = checker.Report()
    checker.check_ima({"ima.bin": b"".join(entries)}, quoted, report)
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
    report = checker.Report()
    checker.check_pcr11({"pcr11.json": json.dumps({"records": [{"sha256": digest.hex(), "string": "leave-initrd"}]}).encode()},
                        {11: hashlib.sha256(bytes(32) + digest).digest()}, report)
    out = capsys.readouterr().out
    assert report.failed and "does not hash to its sha256" in out, out


# --- the independent review of E-473 (RE-1 to RE-9, evidence/attestation/e473/README.md) --------------------------------------
def rewrite_sums(folder: Path) -> None:
    """SHA256SUMS as somebody who changed the folder would write it again: it proves no origin, only that nothing changed since."""
    names = sorted(str(p.relative_to(folder)) for p in folder.rglob("*")
                   if p.is_file() and not p.is_symlink() and p.name not in ("SHA256SUMS", "README.txt"))
    (folder / "SHA256SUMS").write_text("".join(f"{hashlib.sha256((folder / n).read_bytes()).hexdigest()}  {n}\n" for n in names))


def genuine(tmp_path: Path, folder: str = "files") -> Path:
    rc, out, text = write(tmp_path, bundle(NAME), folder)
    assert rc == 0, text
    return out


def soft_tpm(tmp_path: Path):
    sys.path.insert(0, str(ROOT / "tests"))
    import softpc
    if softpc.missing_programs() or MISSING:
        pytest.skip(f"not installed: {', '.join(softpc.missing_programs() + MISSING)}")
    return softpc.SoftPC(tmp_path / "pc", softpc.Maker(tmp_path / "ca")).power_on(NAME)


HIDDEN = 16                         # the debug PCR, which any locality may extend
SIGNED_ORDER = [0, 1, 2, 3, HIDDEN, *range(5, 16)]


@needs_tools
@pytest.mark.parametrize("honest", [True, False], ids=["honest-selection", "other-pcrs-labelled-as-the-bound-ones"])
def test_a_quote_of_other_pcrs_labelled_as_the_bound_ones_fails(tmp_path, honest):
    """RE-1. A PC whose PCR 4 is wrong (another boot loader) extends the good log's PCR 4 events into PCR 16, quotes PCR 16 in
    PCR 4's place (sha256:0,1,2,3,16 + sha256:5-15, sixteen values) and labels the values 0-15 in quote.pcrs. tpm2_checkquote
    before tpm2-tools 5.7 takes the numbers from that file (CVE-2024-29039), the values hash to the signed digest in that
    order, and a genuine TPM signs. Only the signed selection tells. The honest quote of the same PC shows that PCR 4 is wrong."""
    pc = soft_tpm(tmp_path)
    work = tmp_path / "tpm"
    work.mkdir()
    try:
        tool = lambda *a: subprocess.run(a, cwd=work, check=True, capture_output=True, text=True, timeout=60,  # noqa: E731
                                         env={**__import__("os").environ, "TPM2TOOLS_TCTI": pc.tcti}).stdout
        good = tcg.parse((VEC / NAME / "eventlog.bin").read_bytes())
        for ev in good.events:
            if ev.type != tcg.EV_NO_ACTION and ev.pcr == 4:
                tool("tpm2_pcrextend", f"{HIDDEN}:sha256={ev.digests['sha256'].hex()}")
        tool("tpm2_pcrextend", f"4:sha256={'ee' * 32}")
        tool("tpm2_createek", "-c", "ek.ctx", "-G", "rsa", "-u", "ek.pub")
        tool("tpm2_createak", "-C", "ek.ctx", "-c", "ak.ctx", "-G", "rsa", "-g", "sha256", "-s", "rsassa", "-u", "ak.pub")
        tool("tpm2_flushcontext", "-t")
        quote_nonce = "ab" * 32
        if honest:
            tool("tpm2_quote", "-c", "ak.ctx", "-l", "sha256:0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15", "-q", quote_nonce,
                 "-m", "quote.msg", "-s", "quote.sig", "-o", "quote.pcrs", "-g", "sha256")
        else:
            tool("tpm2_quote", "-c", "ak.ctx", "-l", f"sha256:0,1,2,3,{HIDDEN}+sha256:5,6,7,8,9,10,11,12,13,14,15", "-q", quote_nonce,
                 "-m", "quote.msg", "-s", "quote.sig", "-g", "sha256")
            read = tool("tpm2_pcrread", "sha256:0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16")
            actual = {int(p): bytes.fromhex(v) for p, v in re.findall(r"^\s+(\d+)\s*:\s*0x([0-9A-Fa-f]{64})\s*$", read, re.M)}
            assert actual[HIDDEN] == good.replay("sha256")[4] != actual[4]
            (work / "quote.pcrs").write_bytes(export.serialized_pcrs({label: actual[p] for label, p in enumerate(SIGNED_ORDER)}))
    finally:
        pc.power_off()
    out = genuine(tmp_path)
    for f in ("ek.pub", "ak.pub", "quote.msg", "quote.sig", "quote.pcrs"):
        (out / f).write_bytes((work / f).read_bytes())
    for f in ("ek.der", "ek.pem"):
        (out / f).unlink()
    rewrite_sums(out)
    rc, text = check(out, "--nonce", quote_nonce)
    seen = lines(text)
    assert rc == 1, text
    if honest:
        assert seen["quote"] == "PASS" and seen["firmware log"] == "FAIL" and "differs from the quote in PCR 4\n" in text, text
    else:
        assert seen["quote"] == "FAIL" and "selects sha256:0,1,2,3,16 + sha256:5,6,7,8,9,10,11,12,13,14,15" in text, text
        assert "firmware log" not in seen, text


@needs_tools
def test_a_file_named_after_the_nonce_does_not_stand_in_for_it(tmp_path):
    """RE-2. tpm2-tools read -q's value as a file first when one of that name is in the working directory."""
    out = genuine(tmp_path)
    new = "11" * 32
    (out / new).write_bytes(bytes.fromhex(nonce(NAME)))
    rewrite_sums(out)
    rc, text = check(out, "--nonce", new)
    assert rc == 1 and lines(text)["quote"] == "FAIL", text


@needs_tools
def test_the_systems_own_ca_store_is_not_trusted(tmp_path):
    """RE-3. A certificate for the EK's key from a CA that only the system's store (here SSL_CERT_DIR) holds, for example a web
    CA, must not pass as a TPM maker's: only --ek-roots counts."""
    import datetime
    import os
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID
    out = genuine(tmp_path)
    ek = (out / "ek.pub").read_bytes()
    key = rsa.RSAPublicNumbers(65537, int.from_bytes(ek[-256:], "big")).public_key()
    ca = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    now = datetime.datetime.now(datetime.timezone.utc)

    def cert(subject, public, is_ca):
        n = lambda s: x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, s)])  # noqa: E731
        return (x509.CertificateBuilder().subject_name(n(subject)).issuer_name(n("Some web CA")).public_key(public)
                .serial_number(x509.random_serial_number()).not_valid_before(now - datetime.timedelta(days=1))
                .not_valid_after(now + datetime.timedelta(days=1)).add_extension(x509.BasicConstraints(is_ca, None), True)
                .sign(ca, hashes.SHA256()))
    leaf = cert("not a TPM", key, False)
    (out / "ek.pem").write_bytes(leaf.public_bytes(serialization.Encoding.PEM))
    (out / "ek.der").write_bytes(leaf.public_bytes(serialization.Encoding.DER))
    rewrite_sums(out)
    store = tmp_path / "store"
    store.mkdir()
    (store / "ca.pem").write_bytes(cert("Some web CA", ca.public_key(), True).public_bytes(serialization.Encoding.PEM))
    h = subprocess.run(["openssl", "x509", "-in", str(store / "ca.pem"), "-noout", "-hash"], capture_output=True, text=True).stdout.strip()
    (store / "ca.pem").rename(store / f"{h}.0")
    r = subprocess.run([sys.executable, "-I", str(CHECK), str(out), "--nonce", nonce(NAME), "--ek-roots",
                        str(VEC / "lab-swtpm-ca-root.pem")], capture_output=True, text=True, timeout=300,
                       env={**os.environ, "SSL_CERT_DIR": str(store), "SSL_CERT_FILE": str(store / f"{h}.0")})
    assert r.returncode == 1 and lines(r.stdout)["EK certificate's chain"] == "FAIL", r.stdout


def without(*names):
    def change(out: Path):
        for n in names:
            (out / n).unlink()
        rewrite_sums(out)
    return change


def unlisted(out: Path):
    (out / "notes.txt").write_text("not written by evidence-files.py\n")


def other_der(out: Path):
    raw = bytearray((out / "ek.der").read_bytes())
    raw[-1] ^= 1
    (out / "ek.der").write_bytes(bytes(raw))
    rewrite_sums(out)


def no_sums(out: Path):
    (out / "SHA256SUMS").unlink()


@needs_tools
@pytest.mark.parametrize("change, what", [
    (without("ek.der", "ek.pem"), "EK certificate"), (without("ima.bin"), "IMA list"), (no_sums, "SHA256SUMS"),
    (unlisted, "SHA256SUMS"), (other_der, "EK certificate")],
    ids=["no-certificate-but-roots", "no-ima-list", "no-sums", "a-file-not-in-the-sums", "der-and-pem-differ"])
def test_a_part_that_is_missing_or_does_not_fit_fails(tmp_path, change, what):
    """RE-4. A check that cannot run because its file is gone must not let the folder exit 0."""
    out = genuine(tmp_path)
    change(out)
    rc, text = check(out, "--nonce", nonce(NAME), "--ek-roots", str(VEC / "lab-swtpm-ca-root.pem"))
    assert rc == 1 and lines(text).get(what) == "FAIL", text


@needs_tools
def test_without_openssl_it_cannot_run(tmp_path):
    import os
    out = genuine(tmp_path)
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for t in ("tpm2_checkquote", "tpm2_eventlog", "tpm2_print"):
        (bin_dir / t).symlink_to(shutil.which(t))
    r = subprocess.run([sys.executable, "-I", str(CHECK), str(out), "--nonce", nonce(NAME), "--ek-roots",
                        str(VEC / "lab-swtpm-ca-root.pem")], capture_output=True, text=True, timeout=300,
                       env={**os.environ, "PATH": str(bin_dir)})
    assert r.returncode == 2 and "openssl" in r.stderr, r.stdout + r.stderr


@needs_tools
def test_an_ima_entry_for_another_pcr_fails(tmp_path):
    """RE-5. IMA's list explains PCR 10 only; an entry for another PCR would be skipped in the replay."""
    def junk(b):
        raw = base64.b64decode(b["ima_log"])
        data = b"junk"
        entry = struct.pack("<I", 12) + hashlib.sha1(data).digest() + struct.pack("<I", 6) + b"ima-ng" + struct.pack("<I", 4) + data
        at = ima_entry_at(raw, 1)
        b["ima_log"] = b64(raw[:at] + entry + raw[at:])
    rc, seen, text = changed(tmp_path, junk)
    assert rc == 1 and seen["IMA list"] == "FAIL" and "PCR 12" in text, text


@pytest.mark.parametrize("entries", [0, 2])
def test_no_ima_entry_bound_to_the_quote_fails(tmp_path, capsys, entries):
    """RE-5. A quoted PCR 10 of zeros binds no entry of the list: nothing of it is shown."""
    pcrs = {p: bytes([p]) * 32 for p in range(10)}
    listed = [ima_entry(b"boot_aggregate", hashlib.sha256(b"".join(pcrs[p] for p in range(10))).digest()),
              ima_entry(b"/usr/bin/x", b"\x02" * 32)][:entries]
    out = ima_check(tmp_path, listed, {**pcrs, 10: bytes(32)}, capsys)
    assert "FAIL IMA list" in out and "PASS IMA list" not in out, out


@needs_tools
@pytest.mark.parametrize("kind", ["link", "fifo", "too-large"])
def test_a_file_that_is_not_a_plain_file_of_a_sane_size_fails(tmp_path, kind):
    """RE-8. ima.bin as a link (even to the right bytes), a FIFO (a reader would wait for ever) or a file larger than the
    checker reads: each is refused without reading it."""
    import os
    out = genuine(tmp_path)
    good = (out / "ima.bin").read_bytes()
    (out / "ima.bin").unlink()
    if kind == "link":
        (tmp_path / "elsewhere.bin").write_bytes(good)
        (out / "ima.bin").symlink_to(tmp_path / "elsewhere.bin")
    elif kind == "fifo":
        os.mkfifo(out / "ima.bin")
    else:
        with open(out / "ima.bin", "wb") as f:
            f.truncate(300 * 1024 * 1024)
    r = subprocess.run([sys.executable, "-I", str(CHECK), str(out), "--nonce", nonce(NAME)], capture_output=True, text=True,
                       timeout=60)
    why = {"link": "ima.bin (a link)", "fifo": "ima.bin (not a plain file)", "too-large": "ima.bin (larger than"}[kind]
    assert r.returncode == 1 and why in r.stdout and lines(r.stdout).get("IMA list") == "FAIL", r.stdout + r.stderr


@needs_tools
def test_a_link_that_nothing_else_needs_still_fails_the_folder(tmp_path):
    """RE-8. A file the checker refuses to read fails the folder even when no check needs it."""
    out = genuine(tmp_path)
    (out / "notes.txt").symlink_to(out / "attester.json")
    rc, text = check(out, "--nonce", nonce(NAME))
    assert rc == 1 and lines(text)["folder"] == "FAIL" and "notes.txt (a link)" in text, text


@needs_tools
@pytest.mark.parametrize("offset, value", [(0, b"\xff\x54\x43\x48"), (4, b"\x80\x17")], ids=["magic", "type-certify"])
def test_a_message_that_is_no_quote_fails_before_its_signature(tmp_path, offset, value):
    """CVE-2024-29038: tpm2_checkquote before 5.7 did not check the magic. A changed magic or type fails as no quote."""
    out = genuine(tmp_path)
    raw = bytearray((out / "quote.msg").read_bytes())
    raw[offset:offset + len(value)] = value
    (out / "quote.msg").write_bytes(bytes(raw))
    rewrite_sums(out)
    rc, text = check(out, "--nonce", nonce(NAME))
    assert rc == 1 and "not a quote that a TPM made" in text, text


@needs_tools
def test_the_quote_is_read_the_same_by_tpm2_print_and_the_checker(tmp_path):
    """The checker reads quote.msg itself and compares what it read with tpm2_print's reading, so that the two parsers cannot
    disagree unseen (here a tpm2_print that prints another extraData)."""
    import os
    out = genuine(tmp_path)
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "tpm2_print").write_text(f"#!/bin/sh\n{shutil.which('tpm2_print')} \"$@\" | sed 's/^\\(extraData: \\)../\\100/'\n")
    (bin_dir / "tpm2_print").chmod(0o755)
    r = subprocess.run([sys.executable, "-I", str(CHECK), str(out), "--nonce", nonce(NAME)], capture_output=True, text=True,
                       env={**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}"}, timeout=300)
    assert r.returncode == 1 and "tpm2_print reads quote.msg otherwise" in r.stdout, r.stdout + r.stderr


@needs_tools
def test_the_pcr_values_are_bound_to_the_signed_digest_by_the_checker_itself(tmp_path):
    """The checker hashes the PCR values that tpm2_checkquote printed and compares them with the signed digest, so a
    tpm2_checkquote that compares nothing, or prints other values than it compared, cannot make the firmware log pass."""
    import os
    out = genuine(tmp_path)
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "tpm2_checkquote").write_text(f"#!/bin/sh\n{shutil.which('tpm2_checkquote')} \"$@\" | "
                                             "sed 's/^\\(    4 *: 0x\\)../\\1ff/'\n")
    (bin_dir / "tpm2_checkquote").chmod(0o755)
    r = subprocess.run([sys.executable, "-I", str(CHECK), str(out), "--nonce", nonce(NAME)], capture_output=True, text=True,
                       env={**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}"}, timeout=300)
    assert r.returncode == 1 and lines(r.stdout)["quote"] == "FAIL" and "signed digest" in r.stdout, r.stdout + r.stderr


def test_pcr11_records_with_their_words_pass(tmp_path, capsys):
    """RE-9. Records that replay to the quoted PCR 11, with and without their word, pass."""
    words = ["enter-initrd", "tgos-posture:v2 kernel=7.3.6", None]
    digests = [hashlib.sha256(w.encode()).digest() if w else b"\x07" * 32 for w in words]
    value = bytes(32)
    for d in digests:
        value = hashlib.sha256(value + d).digest()
    records = [{"sha256": d.hex(), **({"string": w} if w else {})} for w, d in zip(words, digests)]
    report = checker.Report()
    checker.check_pcr11({"pcr11.json": json.dumps({"records": records}).encode()}, {11: value}, report)
    out = capsys.readouterr().out
    assert not report.failed and "PASS PCR 11 records: 3 records (2 with their word)" in out, out


@pytest.mark.parametrize("pcr11, word", [(bytes(32), "PASS"), (b"\x01" * 32, "FAIL")])
def test_without_pcr11_records_only_an_unextended_pcr11_passes(capsys, pcr11, word):
    report = checker.Report()
    checker.check_pcr11({}, {11: pcr11}, report)
    out = capsys.readouterr().out
    assert f"{word} PCR 11 records" in out, out


@needs_tools
def test_the_last_line_says_what_the_files_cannot_show(tmp_path):
    """RE-6. Every line checks that the files agree; none shows that a TPM made the quote."""
    rc, text = check(genuine(tmp_path), "--nonce", nonce(NAME))
    assert rc == 0, text
    last = text.strip().splitlines()[-1]
    assert last.startswith("NOTE") and "cannot show that a TPM made" in last and "credential activation" in last, last


# --- E-474: the data of each event whose digest covers it -------------------------------------------------------------------
def events_of(raw: bytes):
    """(index, pcr, type, offset of data, length of data) of each event of a crypto-agile log after the Spec ID event."""
    pos = 32 + struct.unpack_from("<I", raw, 28)[0]
    spec = raw[32:pos]
    sizes = {struct.unpack_from("<H", spec, 28 + 4 * i)[0]: struct.unpack_from("<H", spec, 30 + 4 * i)[0]
             for i in range(struct.unpack_from("<I", spec, 24)[0])}
    k = 0
    while pos < len(raw):
        pcr, etype, count = struct.unpack_from("<III", raw, pos)
        p = pos + 12
        for _ in range(count):
            p += 2 + sizes[struct.unpack_from("<H", raw, p)[0]]
        size = struct.unpack_from("<I", raw, p)[0]
        yield k, pcr, etype, p + 4, size
        pos, k = p + 4 + size, k + 1


def with_data_changed(pick, where: int = -1):
    """Change one byte (at `where` in its data) of the first event that `pick(pcr, type, data)` chooses; its digest stays."""
    def change(b):
        raw = bytearray(base64.b64decode(b["event_log"]))
        k, pcr, etype, at, size = next(e for e in events_of(bytes(raw)) if pick(e[1], e[2], bytes(raw[e[3]:e[3] + e[4]])))
        raw[at + where % size] ^= 0x01
        b["event_log"] = b64(bytes(raw))
    return change


EVENT_DATA_CASES = {
    "secure-boot-variable": lambda pcr, t, d: t == tcg.EV_EFI_VARIABLE_DRIVER_CONFIG and "SecureBoot".encode("utf-16-le") in d,
    "db-or-dbx-authority": lambda pcr, t, d: t == tcg.EV_EFI_VARIABLE_AUTHORITY,
    "separator": lambda pcr, t, d: t == tcg.EV_SEPARATOR,
    "firmware-action": lambda pcr, t, d: t == tcg.EV_EFI_ACTION,
    "grub-command": (lambda pcr, t, d: t == tcg.EV_IPL and pcr == 8 and d.startswith(b"grub_cmd: "), 12),
    "kernel-command-line": (lambda pcr, t, d: t == tcg.EV_IPL and pcr == 8 and d.startswith(b"kernel_cmdline: "), 18),
}


@needs_tools
@pytest.mark.parametrize("case", sorted(EVENT_DATA_CASES))
def test_event_data_that_its_digest_does_not_cover_fails(tmp_path, case):
    """E-474. The replay uses only digests, so changed data with the old digest replays the same: a Secure Boot variable that
    says "on" while the TPM measured "off" would pass. The checker hashes the data of every event whose digest covers it."""
    pick, where = EVENT_DATA_CASES[case] if isinstance(EVENT_DATA_CASES[case], tuple) else (EVENT_DATA_CASES[case], -1)
    rc, seen, text = changed(tmp_path, with_data_changed(pick, where))
    assert rc == 1 and seen["firmware event data"] == "FAIL" and seen["firmware log"] == "PASS", text


@needs_tools
def test_the_log_is_read_the_same_by_tpm2_eventlog_and_the_checker(tmp_path):
    """E-474. The checker replays the log itself too, and a tpm2_eventlog that prints another value is seen."""
    import os
    out = genuine(tmp_path)
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "tpm2_eventlog").write_text(f"#!/bin/sh\n{shutil.which('tpm2_eventlog')} \"$@\" | "
                                           "sed 's/^\\(    7 *: 0x\\)../\\1ff/'\n")
    (bin_dir / "tpm2_eventlog").chmod(0o755)
    r = subprocess.run([sys.executable, "-I", str(CHECK), str(out), "--nonce", nonce(NAME)], capture_output=True, text=True,
                       env={**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}"}, timeout=300)
    assert r.returncode == 1 and "tpm2_eventlog replays PCR 7 otherwise than this tool" in r.stdout, r.stdout + r.stderr


@pytest.mark.parametrize("name", VECTORS)
def test_the_checkers_own_reading_of_the_log_agrees_with_tgos(name):
    """Its replay and its list of events whose data the digest covers are TGOS's (tcg.check_event_data), for every vector."""
    for raw in ((VEC / name / "eventlog.bin").read_bytes(), tcg.without_private_data((VEC / name / "eventlog.bin").read_bytes())):
        events, replay = checker.firmware_events(raw)
        ours = tcg.parse(raw)
        assert replay == ours.replay("sha256")
        want = {"bound": True, "mismatch": False}
        assert [e["bound"] for e in events] == [want.get(tcg.check_event_data(ev)) for ev in ours.events]
        assert sum(e["bound"] is True for e in events) >= 10 and False not in [e["bound"] for e in events]


@needs_tools
def test_a_startup_locality_of_3_starts_pcr0_as_tgos_and_tpm2_eventlog_start_it():
    """A firmware that starts in locality 3 (an H-CRTM) logs a StartupLocality event; PCR 0 then starts at 0...03."""
    raw = (VEC / NAME / "eventlog.bin").read_bytes()
    at = 32 + struct.unpack_from("<I", raw, 28)[0]
    event = (struct.pack("<III", 0, tcg.EV_NO_ACTION, 2) + struct.pack("<H", 0x0004) + bytes(20) + struct.pack("<H", 0x000B)
             + bytes(32) + struct.pack("<I", 17) + b"StartupLocality\0\x03")
    log = raw[:at] + event + raw[at:]
    _events, mine = checker.firmware_events(log)
    r = subprocess.run(["tpm2_eventlog", "/dev/stdin"], input=log, capture_output=True, timeout=60)
    assert r.returncode == 0 and mine[0] == tcg.parse(log).replay("sha256")[0] == checker.sha256_pcrs(r.stdout.decode())[0]
    assert mine[0] != tcg.parse(raw).replay("sha256")[0]


@needs_tools
def test_a_log_that_this_tool_cannot_read_fails_its_event_data(tmp_path):
    def cut(b):
        b["event_log"] = b64(base64.b64decode(b["event_log"])[:-3])
    rc, seen, text = changed(tmp_path, cut)
    assert rc == 1 and seen["firmware event data"] == "FAIL" and "cannot read the log" in text, text


# --- the review of E-474 (RD-1 to RD-5, evidence/attestation/e474/README.md) -----------------------------------------------
ALG_IDS = {"sha1": 0x0004, "sha256": 0x000B, "sha384": 0x000C, "sha512": 0x000D}


def rebuilt(raw: bytes, pick, *, spec=None, data=None, etype=None, extra_digests=(), pcr=None) -> bytes:
    """The log again, with the first event that `pick(ev)` chooses changed; every digest it had stays."""
    head = raw[:32 + struct.unpack_from("<I", raw, 28)[0]]
    if spec:
        body = spec(bytearray(head[32:]))
        head = head[:28] + struct.pack("<I", len(body)) + bytes(body)
    out, done = head, False
    for ev in tcg.parse(raw).events:
        digests = [(ALG_IDS[n], v) for n, v in ev.digests.items()]
        d, t, p = ev.data, ev.type, ev.pcr
        if not done and pick(ev):
            done = True
            d, t, p = (data(ev) if data else d), (etype if etype is not None else t), (pcr if pcr is not None else p)
            digests += list(extra_digests)
        out += struct.pack("<III", p, t, len(digests)) + b"".join(struct.pack("<H", a) + v for a, v in digests)
        out += struct.pack("<I", len(d)) + d
    assert done
    return out


def secure_boot_event(ev) -> bool:
    return ev.type == tcg.EV_EFI_VARIABLE_DRIVER_CONFIG and "SecureBoot".encode("utf-16-le") in ev.data


def flipped_value(ev) -> bytes:
    return ev.data[:-1] + bytes([ev.data[-1] ^ 1])


def log_changed(tmp_path, log: bytes) -> tuple[int, dict, str]:
    return changed(tmp_path, lambda b: b.__setitem__("event_log", b64(log)))


@needs_tools
def test_a_digest_size_that_is_not_the_algorithms_own_fails(tmp_path):
    """RD-1. The Spec ID event says SM3 digests have 2048 bytes. tpm2_eventlog reads 32, so it takes the bytes after them as
    the event's data (a SecureBoot variable that says off), while a reader of the declared size takes the real data. The
    sha256 digests, and so both replays, stay the same."""
    raw = tcg.without_private_data((VEC / NAME / "eventlog.bin").read_bytes())

    def declare(spec):
        n = struct.unpack_from("<I", spec, 24)[0]
        spec[28 + 4 * n:28 + 4 * n] = struct.pack("<HH", 0x0012, 2048)
        struct.pack_into("<I", spec, 24, n + 1)
        return spec

    def hidden(ev):
        forged = flipped_value(ev)
        return forged + bytes(2048 - 32 - 4 - len(forged)) + struct.pack("<I", len(ev.data)) + ev.data
    log = rebuilt(raw, secure_boot_event, spec=declare, data=hidden, extra_digests=[(0x0012, bytes(32))])
    rc, seen, text = log_changed(tmp_path, log)
    assert rc == 1 and seen["firmware event data"] == "FAIL" and "0x0012 digests of 2048 bytes" in text, text


@needs_tools
@pytest.mark.parametrize("case", ["secure-boot-variable-as-boot-variable", "kernel-command-line-without-its-prefix",
                                  "grub-command-as-another-type"])
def test_data_that_no_digest_covers_is_not_waved_through(tmp_path, case):
    """RD-2. An event's type is not in its digest. Changing it, or the prefix GRUB's rule reads, must not switch the check off
    for a Secure Boot variable or an event in GRUB's PCR 8."""
    raw = tcg.without_private_data((VEC / NAME / "eventlog.bin").read_bytes())
    if case == "secure-boot-variable-as-boot-variable":
        log = rebuilt(raw, secure_boot_event, data=flipped_value, etype=tcg.EV_EFI_VARIABLE_BOOT)
    elif case == "kernel-command-line-without-its-prefix":
        log = rebuilt(raw, lambda ev: ev.pcr == 8 and ev.data.startswith(b"kernel_cmdline: "),
                      data=lambda ev: b"kernel_cmdline:\tima=off\0")
    else:
        log = rebuilt(raw, lambda ev: ev.pcr == 8 and ev.data.startswith(b"grub_cmd: "), etype=tcg.EV_EVENT_TAG,
                      data=lambda ev: b"grub_cmd: set debug=all\0")
    rc, seen, text = log_changed(tmp_path, log)
    assert rc == 1 and seen["firmware event data"] == "FAIL" and "no digest covers it" in text, text


@needs_tools
@pytest.mark.parametrize("pcr, word", [(23, "PASS"), (30, "FAIL")])
def test_events_outside_the_quoted_pcrs_are_not_vouched_for(tmp_path, pcr, word):
    """RD-3. A self-consistent event appended for PCR 23, which the quote does not cover, is named and not counted; one for
    PCR 30, which no TPM has, fails."""
    sys.path.insert(0, str(ROOT / "tests"))
    import test_ima_seal as seal
    raw = tcg.without_private_data((VEC / NAME / "eventlog.bin").read_bytes())
    for d in ("before", "after"):
        (tmp_path / d).mkdir()
    _rc, seen0, text0 = changed(tmp_path / "before", lambda b: None)
    log = raw + seal.tcg_event(pcr, tcg.EV_SEPARATOR, bytes(4))
    rc, seen, text = log_changed(tmp_path / "after", log)
    count = lambda t: re.search(r"^PASS firmware event data: the data of (\d+) events", t, re.M).group(1)  # noqa: E731
    assert seen["firmware event data"] == word, text
    if word == "PASS":
        assert rc == 0 and count(text) == count(text0) and "NOTE firmware log, unquoted PCRs: it has events for PCR 23" in text
    else:
        assert rc == 1 and "PCR 30, which no TPM has" in text


@pytest.mark.parametrize("change", ["two-sha256-digests", "no-digest"])
def test_an_event_with_two_digests_of_one_algorithm_or_none_is_refused(change):
    raw = tcg.without_private_data((VEC / NAME / "eventlog.bin").read_bytes())
    k, pcr, etype, at, size = next(e for e in events_of(raw) if e[2] == tcg.EV_SEPARATOR)
    pos = 32 + struct.unpack_from("<I", raw, 28)[0]
    for _ in range(k):
        n = struct.unpack_from("<I", raw, pos + 8)[0]
        p = pos + 12
        for _ in range(n):
            p += 2 + {0x0004: 20, 0x000B: 32, 0x000C: 48, 0x000D: 64}[struct.unpack_from("<H", raw, p)[0]]
        pos = p + 4 + struct.unpack_from("<I", raw, p)[0]
    pcr, etype = struct.unpack_from("<II", raw, pos)
    sha256 = struct.pack("<H", 0x000B) + hashlib.sha256(raw[at:at + size]).digest()
    digests = sha256 * 2 if change == "two-sha256-digests" else b""
    event = struct.pack("<III", pcr, etype, 2 if digests else 0) + digests + struct.pack("<I", size) + raw[at:at + size]
    log = raw[:pos] + event + raw[at + size:]
    with pytest.raises(ValueError, match="two sha256 digests" if digests else "carries 0 digests"):
        checker.firmware_events(log)
