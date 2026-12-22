"""E-379 (D-181, TGOS-PRIV-1): `tgos attest` sends the firmware's events of PCR 1 and PCR 5 without their data.

Those events name the PC: PCR 5's GPT event holds the disk's GUID and every partition's GUID and name, and PCR 1's boot
variables hold the firmware's boot entries with their device paths (partition GUIDs, a network card's MAC address in a
network boot entry). A verifier replays a PCR from the digests alone, and no check reads that data, so the agent keeps
each event's PCR, type and digests and drops the data. It keeps the data of the types whose data the parser binds to the
digest (tcg.check_event_data: separators, EFI actions, configuration variables), because a check may read those and they
name nothing. These tests show that the sent log replays as before, that the verifier gives the same result, that no
check reads the dropped data, and that the agent sends nothing when it cannot read the log.
"""
from __future__ import annotations

import base64
import json
import random
import struct
from pathlib import Path

import pytest

import test_ima_seal as S
from test_boot_files import VEC
from test_bootpath_r4 import vfy  # noqa: F401  (module fixture: SimTPM + the real Verifier)
from tgos.eventlog import tcg

VECTORS = sorted(p for p in VEC.iterdir() if (p / "eventlog.bin").exists())
PROTECTED = ("tgos-0.1.8-protected", "tgos-0.1.8-general", "tgos-dev-protected", "tgos-dev-general")


def _raw(vec: Path) -> bytes:
    return (vec / "eventlog.bin").read_bytes()


def _dropped(ev) -> bool:
    return tcg.withheld(ev)


# --- what is sent -------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("vec", VECTORS, ids=lambda p: p.name)
def test_the_sent_log_keeps_every_event_and_digest_and_drops_the_data_of_pcr_1_and_5(vec):
    raw = _raw(vec)
    sent = tcg.without_private_data(raw)
    a, b = tcg.parse(raw), tcg.parse(sent)
    assert len(a.events) == len(b.events) and a.replay("sha256") == b.replay("sha256") and a.replay("sha1") == b.replay("sha1")
    assert (a.spec_version, a.algorithms, a.vendor_info) == (b.spec_version, b.algorithms, b.vendor_info)
    dropped = 0
    for x, y in zip(a.events, b.events):
        assert (x.index, x.pcr, x.type, x.digests) == (y.index, y.pcr, y.type, y.digests)
        if _dropped(x):
            assert y.data == tcg.withheld_data(x) and not y.data.strip(b"\0"), (vec.name, x.index)
            dropped += bool(x.data)
        elif x.type in tcg.IMAGE_LOAD_TYPES:
            assert len(y.data) == len(x.data) and y.data[:32] == x.data[:32], (vec.name, x.index)
            assert y.decoded.device_path == x.decoded.device_path, (vec.name, x.index)    # what the checks read
        else:
            assert y.data == x.data, (vec.name, x.index)
    assert dropped >= 5, vec.name                       # every vector has GPT and boot variables there
    assert tcg.without_private_data(sent) == sent       # sending it again changes nothing


@pytest.mark.parametrize("vec", VECTORS, ids=lambda p: p.name)
def test_no_disk_or_partition_guid_and_no_boot_entry_is_left_in_the_sent_log(vec):
    raw = _raw(vec)
    sent = tcg.without_private_data(raw)
    log = tcg.parse(raw)
    gpt = [e for e in log.events if e.type in (tcg.EV_EFI_GPT_EVENT, tcg.EV_EFI_GPT_EVENT2)]
    assert gpt and all(e.pcr == 5 for e in gpt)
    secrets = []
    for e in gpt:
        secrets.append(e.data[56:72])                   # EFI_PARTITION_TABLE_HEADER.DiskGUID
        count = struct.unpack_from("<Q", e.data, 92)[0]
        for i in range(count):
            entry = e.data[100 + 128 * i:100 + 128 * (i + 1)]
            secrets.append(entry[16:32])                # UniquePartitionGUID
    boot = [e for e in log.events if e.type in (tcg.EV_EFI_VARIABLE_BOOT, tcg.EV_EFI_VARIABLE_BOOT2)]
    assert boot and all(e.pcr == 1 for e in boot)
    secrets += [e.data[32:] for e in boot if len(e.data) > 40]      # the variable's name and contents
    assert len(secrets) >= 4 and all(s in raw for s in secrets)
    assert not [s.hex() for s in secrets if s in sent], vec.name


def _image_event(path_nodes: bytes) -> bytes:
    dp = path_nodes + bytes([0x7F, 0xFF, 4, 0])
    return struct.pack("<QQQQ", 0x1000, 0x2000, 0, len(dp)) + dp


def _node(typ: int, sub: int, payload: bytes) -> bytes:
    return bytes([typ, sub]) + struct.pack("<H", 4 + len(payload)) + payload


def test_an_image_load_event_keeps_its_path_and_loses_the_disk_and_device_identifiers():
    guid, mac, eui = bytes(range(16)), bytes.fromhex("0a1b2c3d4e5f") + bytes(26), bytes.fromhex("1122334455667788")
    hd = struct.pack("<IQQ", 2, 0x800, 0x12C000) + guid + bytes([2, 2])
    path = "\\EFI\\fedora\\shimx64.efi".encode("utf-16-le") + b"\0\0"
    nodes = (_node(2, 1, struct.pack("<II", 0x0A0341D0, 0)) + _node(1, 1, bytes([0, 1])) + _node(3, 11, mac + bytes([1]))
             + _node(3, 23, struct.pack("<I", 1) + eui) + _node(4, 1, hd) + _node(4, 4, path))
    data = _image_event(nodes)
    out = tcg._without_device_ids(data)
    assert len(out) == len(data) and out[:32] == data[:32]
    for secret in (guid, mac[:6], eui, struct.pack("<Q", 0x12C000)):
        assert secret in data and secret not in out
    from tgos.eventlog import uefi
    assert uefi.parse_image_load_event(out).device_path == uefi.parse_image_load_event(data).device_path
    assert "shimx64.efi" in uefi.parse_image_load_event(out).device_path and "HD(2,GPT)" in uefi.parse_image_load_event(out).device_path
    # a node that runs past the path, and a path longer than the event: the rest is zeroed, nothing is kept by mistake
    bad = data[:34] + struct.pack("<H", 0xFFFF) + data[36:]          # the first node's length runs past the path
    assert tcg._without_device_ids(bad) == bad[:32] + bytes(len(bad) - 32)
    long = struct.pack("<QQQQ", 0, 0, 0, 10_000) + nodes
    assert tcg._without_device_ids(long) == long[:32] + bytes(len(nodes))


def test_a_log_padded_by_the_firmware_is_sent_without_the_padding():
    raw = _raw(VEC / "tgos-0.1.8-protected")
    for pad in (b"\xff" * 7, b"\x00" * 11, b"\xff" * 4096):
        assert tcg.without_private_data(raw + pad) == tcg.without_private_data(raw)


@pytest.mark.parametrize("cut", [10, 31, 200, -3])
def test_a_log_that_cannot_be_read_is_refused_not_sent_in_part(cut):
    raw = _raw(VEC / "tgos-0.1.8-protected")
    with pytest.raises(tcg.EventLogError):
        tcg.without_private_data(raw[:cut])


# --- the verifier gives the same result ---------------------------------------------------------------------------------
@pytest.mark.parametrize("name", PROTECTED)
def test_the_real_verifier_gives_the_same_result_without_that_data(vfy, name):  # noqa: F811
    from test_bootpath_r4 import runtime
    from tgos.evidence import REQUIRED_BOUND_PCRS
    raw = _raw(VEC / name)
    ima_bytes = S.ima_with_boot_aggregate(S.raw_ima(name), S.aggregate(raw))
    pcrs = S.quoted_pcrs(name)
    pcrs.update({p: v for p, v in tcg.parse(raw).replay("sha256").items() if p in REQUIRED_BOUND_PCRS})
    from tgos.eventlog import ima
    pcrs[10] = ima.parse(ima_bytes).replay_prefixes()[-1]
    results = [S.appraise(vfy, name, log, pcrs, ima_bytes, runtime=runtime(name))
               for log in (raw, tcg.without_private_data(raw))]
    full, sent = ({c["id"]: (c["status"], c["detail"]) for c in r["checks"]} for r in results)
    assert full == sent and S.state(results[0]) == S.state(results[1]), name
    if "protected" in name:
        assert S.state(results[0]) == "met_on_virtual_tpm", (name, S.state(results[0]))


@pytest.mark.parametrize("name", PROTECTED)
def test_the_signed_result_names_no_file_system_of_the_pc(vfy, name):  # noqa: F811
    """The measured command line names the PC's file systems by UUID (root=UUID=, boot=UUID=). The checks read it; the
    signed result shows each such UUID as <uuid>, also where a check's text would repeat it, and it is still signed."""
    import re
    from test_bootpath_r4 import runtime
    from tgos.eventlog import ima
    from tgos.evidence import REQUIRED_BOUND_PCRS
    from tgos.verifier.service import HIDDEN_UUID, verify_result_signature
    raw = _raw(VEC / name)
    line = tcg.parse(raw)
    ima_bytes = S.ima_with_boot_aggregate(S.raw_ima(name), S.aggregate(raw))
    pcrs = S.quoted_pcrs(name)
    pcrs.update({p: v for p, v in line.replay("sha256").items() if p in REQUIRED_BOUND_PCRS})
    pcrs[10] = ima.parse(ima_bytes).replay_prefixes()[-1]
    sid, body = S.evidence_body(vfy, name, tcg.without_private_data(raw), pcrs, ima_bytes, runtime=runtime(name))
    signed = vfy[1].appraise(sid, body)
    assert verify_result_signature(signed)
    cmdline = signed["result"]["boot"]["measured_kernel_cmdline"]
    sent = base64.b64decode(body["event_log"])
    ids = set(re.findall(rb"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", sent))
    assert len(ids) >= 2 and all(i in raw for i in ids)                  # root= and boot= of the vector's line
    text = json.dumps(signed["result"])
    assert not [i for i in ids if i.decode() in text], name
    assert cmdline.count(f"UUID={HIDDEN_UUID}") >= 2 and "tgos.mode=" in cmdline, cmdline


def test_only_the_uuids_of_the_line_are_hidden_and_in_any_spelling():
    from tgos.verifier.service import without_file_system_ids
    line = "root=UUID=CE9E9258-69A0-430F-9264-A3178AB59E4C rd.luks.uuid=luks-87e31328-af85-4586-b4d4-a9b0c601dbd5 ro"
    result = {"boot": {"measured_kernel_cmdline": line},
              "checks": [{"detail": "root=UUID=ce9e9258-69a0-430f-9264-a3178ab59e4c is fine",
                          "evidence": {"87E31328-AF85-4586-B4D4-A9B0C601DBD5": ["x"]}}],
              "session_id": "11111111-2222-3333-4444-555555555555"}
    out = without_file_system_ids(result, line)
    assert out["boot"]["measured_kernel_cmdline"] == "root=UUID=<uuid> rd.luks.uuid=<uuid> ro"
    assert out["checks"][0] == {"detail": "root=UUID=<uuid> is fine", "evidence": {"<uuid>": ["x"]}}
    assert out["session_id"] == result["session_id"]                    # not on the line: shown as it is
    assert without_file_system_ids(result, "ro quiet") is result


@pytest.mark.parametrize("vec", VECTORS, ids=lambda p: p.name)
@pytest.mark.parametrize("mode", ["local", "remote"])
def test_no_check_reads_the_data_of_those_events(vec, mode):
    """Whatever the data of those events is (gone, random, another event's), every check says the same: so a later check
    that starts to read it fails here first, and the agent must then send it (security-invariants INV-19)."""
    raw = _raw(vec)

    def results(log: bytes) -> dict:
        checks = _evaluate(vec, mode, log)
        return {c.id: (c.status, c.detail, json.dumps(c.to_dict(), sort_keys=True)) for c in checks} | {
            "verdict": json.dumps(_verdict(checks), sort_keys=True, default=str)}

    want = results(raw)
    rng = random.Random(379)
    log = tcg.parse(raw)
    other = [e.data for e in log.events if e.data]
    for variant in range(4):
        repl = {}
        for e in log.events:
            if _dropped(e):
                repl[e.index] = [b"", bytes(rng.randrange(256) for _ in range(rng.randrange(1, 300))),
                                 rng.choice(other), e.data[::-1]][variant]
        assert results(_with_data(raw, repl)) == want, (vec.name, mode, variant)


def _evaluate(vec: Path, mode: str, log: bytes) -> list:
    """evaluate() on the vector's boot with `log` as its firmware log, as tgos status and the verifier run it."""
    import test_boot_files as B
    import test_kernel_modules as T
    from tgos.eventlog import ima
    from tgos.policy import measured
    from tgos.policy.checks import EvalContext, RuntimeState, evaluate
    from tgos.policy.wellknown import WellKnownKeys
    wk = WellKnownKeys.load()
    mb = measured.interpret(tcg.parse(log), bound_pcrs=set(B.REQUIRED_BOUND_PCRS), shims=wk.shims)
    mv = {n: (vec / "mok" / n).read_bytes() for n in S.MOK_NAMES if (vec / "mok" / n).exists()}
    es = ima.parse((vec / "ima.bin").read_bytes()).entries if (vec / "ima.bin").exists() else None
    ctx = EvalContext(mode=mode, log_bound=True, mok_binding=measured.bind_mok_variables(mb, mv), mok_variables=mv,
                      boot_seal="ok", ima_entries=es)
    facts = T.enforcement_ok(mb.kernel_cmdline.raw) if mb.kernel_cmdline else {}
    return evaluate(mb, RuntimeState(**dict(B.cs.CLEAN_RUNTIME, **facts)), wk, ctx)


def _verdict(checks):
    from tgos.policy.checks import eac_v2_verdict
    return eac_v2_verdict(checks)


def _with_data(raw: bytes, data: dict[int, bytes]) -> bytes:
    """The log with the data of the events `data` names replaced; digests, PCRs and types stay."""
    log = tcg.parse(raw)
    out = bytearray(raw[:32 + struct.unpack_from("<I", raw, 28)[0]])
    ids = {v: k for k, v in tcg.HASH_ALGS.items()}
    for e in log.events:
        d = data.get(e.index, e.data)
        out += struct.pack("<III", e.pcr, e.type, len(e.digests))
        out += b"".join(struct.pack("<H", ids[n]) + v for n, v in e.digests.items())
        out += struct.pack("<I", len(d)) + d
    return bytes(out)


# --- the agent ----------------------------------------------------------------------------------------------------------
def _agent(monkeypatch, tmp_path: Path, log: bytes) -> list[dict]:
    from test_audit_verifier import _unpinned_agent
    from tgos.agent import agent
    from tgos.status import collectors
    _unpinned_agent(monkeypatch, tmp_path)
    (tmp_path / "eventlog.bin").write_bytes(log)
    monkeypatch.setattr(collectors, "EVENTLOG", str(tmp_path / "eventlog.bin"))
    posted = []

    def post(url, body, **kw):
        posted.append({"url": url, "body": body})
        if url.endswith("/v1/sessions"):
            return {"session_id": "s1", "credential": base64.b64encode(b"c").decode()}
        raise agent.AgentError("stop after the evidence")
    monkeypatch.setattr(agent, "_post", post)
    return posted


def test_the_agent_sends_the_log_without_that_data(monkeypatch, tmp_path):
    from tgos.agent import agent
    raw = _raw(VEC / "tgos-0.1.8-protected")
    posted = _agent(monkeypatch, tmp_path, raw)
    with pytest.raises(agent.AgentError, match="stop after the evidence"):
        agent.attest("http://127.0.0.1:9", save=False, allow_insecure_http=True)
    evidence = [p["body"] for p in posted if p["url"].endswith("/evidence")]
    assert len(evidence) == 1
    sent = base64.b64decode(evidence[0]["event_log"])
    assert sent == tcg.without_private_data(raw) and sent != raw


def test_the_agent_sends_no_evidence_when_it_cannot_read_the_log(monkeypatch, tmp_path):
    from tgos.agent import agent
    raw = _raw(VEC / "tgos-0.1.8-protected")
    posted = _agent(monkeypatch, tmp_path, raw[:-3])
    with pytest.raises(agent.AgentError, match="firmware's event log"):
        agent.attest("http://127.0.0.1:9", save=False, allow_insecure_http=True)
    assert posted == []                                 # not even the session request with the EK (review RE79-5)


# --- the review's inputs (RE79-1 to RE79-4) -----------------------------------------------------------------------------
MARK = b"SERIAL-1234567890-NAMES-THIS-PC"


def _vector_with(*events: bytes) -> bytes:
    """The 0.1.8 protected log with `events` inserted before its first event."""
    raw = _raw(VEC / "tgos-0.1.8-protected")
    return S.rewrite(raw, insert_before={1: b"".join(events)})


NAMING_TYPES = (tcg.EV_EFI_GPT_EVENT, tcg.EV_EFI_GPT_EVENT2, tcg.EV_EFI_VARIABLE_BOOT, tcg.EV_EFI_VARIABLE_BOOT2,
                tcg.EV_EFI_HANDOFF_TABLES, tcg.EV_EFI_HANDOFF_TABLES2, tcg.EV_PLATFORM_CONFIG_FLAGS,
                tcg.EV_TABLE_OF_DEVICES, tcg.EV_NONHOST_CONFIG, tcg.EV_NONHOST_INFO)


@pytest.mark.parametrize("etype", NAMING_TYPES, ids=lambda t: tcg.EVENT_NAMES.get(t, hex(t)))
@pytest.mark.parametrize("pcr", [0, 1, 2, 4, 6, 7])
def test_an_event_of_a_type_that_names_the_pc_is_sent_without_its_data_in_every_pcr(pcr, etype):
    """Review RE79-2: GPT, boot variables, handoff tables, platform flags and non-host records lose their data whatever
    PCR a firmware puts them in."""
    raw = _vector_with(S.tcg_event(pcr, etype, MARK + bytes(40)))
    sent = tcg.without_private_data(raw)
    assert MARK in raw and MARK not in sent
    assert tcg.parse(sent).replay("sha256") == tcg.parse(raw).replay("sha256")


@pytest.mark.parametrize("pcr", [1, 3, 5, 6])
def test_in_the_private_pcrs_only_bound_data_stays(pcr):
    """Review RE79-1: in PCR 1, 3, 5 and 6 an EV_NO_ACTION record or a vendor's event loses its data; a separator and an
    action string keep theirs, and so does a configuration variable, whose data MB-2 checks against its digest."""
    from tgos.eventlog import uefi
    var = uefi.EFI_GLOBAL_VARIABLE
    guid = bytes.fromhex(var.replace("-", ""))
    guid = guid[3::-1] + guid[5:3:-1] + guid[7:5:-1] + guid[8:]
    name = "Setup".encode("utf-16-le")
    config = guid + struct.pack("<QQ", 5, len(MARK)) + name + MARK
    raw = _vector_with(S.tcg_event(pcr, tcg.EV_NO_ACTION, MARK), S.tcg_event(pcr, 0x00000099, MARK),
                       S.tcg_event(pcr, tcg.EV_EFI_VARIABLE_DRIVER_CONFIG, config))
    sent = tcg.parse(tcg.without_private_data(raw))
    by_type = {e.type: e.data for e in sent.events[:3]}
    assert by_type[tcg.EV_NO_ACTION] == b"" and by_type[0x00000099] == b""
    assert by_type[tcg.EV_EFI_VARIABLE_DRIVER_CONFIG] == config         # sent whole, as D-181 says
    assert not [e for e in tcg.check_all(sent) if e.pcr == pcr]          # MB-2 sees no event that contradicts its digest


def test_only_the_shown_parts_of_a_device_path_are_sent():
    """Review RE79-3: short data, bytes after the path or after its end node, a tail shorter than a node, and vendor or
    BBS nodes are sent as zeros."""
    vendor_hw, vendor_media = _node(1, 4, bytes(16) + MARK), _node(4, 3, bytes(16) + MARK)
    bbs = _node(5, 1, struct.pack("<HH", 2, 0) + MARK + b"\0")
    end = bytes([0x7F, 0xFF, 4, 0])
    cases = {
        "short": MARK[:20],
        "after the path": _image_event(_node(4, 4, "a".encode("utf-16-le") + bytes(2))) + MARK,
        "path length 0": struct.pack("<QQQQ", 0, 0, 0, 0) + MARK,
        "after the end node": struct.pack("<QQQQ", 0, 0, 0, 4 + 4 + len(MARK)) + end + _node(3, 11, MARK),
        "end node payload": struct.pack("<QQQQ", 0, 0, 0, 4 + len(MARK)) + bytes([0x7F, 0xFF]) + struct.pack(
            "<H", 4 + len(MARK)) + MARK,
        "tail": struct.pack("<QQQQ", 0, 0, 0, 3) + MARK[:3],
        "vendor and BBS": _image_event(vendor_hw + vendor_media + bbs),
    }
    for name, data in cases.items():
        out = tcg._without_device_ids(data)
        assert len(out) == len(data), name
        assert MARK[:3] not in (out[32:] if len(data) >= 32 else out), (name, out)
    # a driver in PCR 2 with a MAC address, as a network card's option ROM is logged
    driver = _image_event(_node(1, 1, bytes([0, 3])) + _node(3, 11, MARK[:6] + bytes(26) + b"\x01"))
    raw = _vector_with(S.tcg_event(2, tcg.EV_EFI_BOOT_SERVICES_DRIVER, driver, payload=b"option rom"))
    assert MARK[:6] in raw and MARK[:6] not in tcg.without_private_data(raw)


@pytest.mark.parametrize("text, hidden", [
    ("systemd.machine_id=0123456789abcdef0123456789abcdef ro", "0123456789abcdef0123456789abcdef"),
    ("grub_cmd: search --no-floppy --fs-uuid --set=dev 1234-ABCD", "1234-ABCD"),
    ("grub_cmd: search --fs-uuid 01D9A1B2C3D4E5F6 --set root --no-floppy", "01D9A1B2C3D4E5F6"),
    ("root=PARTUUID=1a2b3c4d-01 ro", "1a2b3c4d-01"),
    ("search --no-floppy --fs-uuid --set=root ce9e9258-69a0-430f-9264-a3178ab59e4c", "ce9e9258-69a0-430f-9264-"),
])
def test_identifiers_from_grubs_text_are_hidden_also_when_a_check_cuts_them(text, hidden):
    """Review RE79-4: the values come from every PCR 8 string, not only the kernel's line, and a check that cuts a long
    word (body[:80]) does not leave a part of one behind."""
    from tgos.verifier.service import HIDDEN_UUID, without_file_system_ids
    result = {"checks": [{"detail": f"GRUB ran '{hidden}' ...", "evidence": [hidden.lower()]}]}
    out = json.dumps(without_file_system_ids(result, text))
    assert hidden.lower() not in out.lower() and HIDDEN_UUID in out, out


def test_the_verifier_looks_for_identifiers_in_every_grub_command_not_only_the_kernel_line():
    """Review RE79-4: a UUID that only a GRUB command names is hidden too (the vector's `search --fs-uuid` names the boot
    file system, which its line also names; here it is another one)."""
    from tgos.policy import measured
    from tgos.verifier.service import file_system_ids, grub_text
    raw = _raw(VEC / "tgos-0.1.8-protected")
    other = "grub_cmd: search --fs-uuid 0badc0de-1111-2222-3333-444455556666 --set x --no-floppy".encode() + b"\0"
    idx = next(e.index for e in tcg.parse(raw).events if e.pcr == 8)
    log = tcg.parse(S.rewrite(raw, insert_before={idx: S.tcg_event(8, tcg.EV_IPL, other, payload=other[10:-1])}))
    mb = measured.interpret(log)
    assert "0badc0de-1111-2222-3333-444455556666" not in mb.kernel_cmdline.raw
    assert "0badc0de-1111-2222-3333-444455556666" in file_system_ids(grub_text(log, mb))
    assert len(file_system_ids(grub_text(log, mb))) == 3                # root=, boot= and the other one
