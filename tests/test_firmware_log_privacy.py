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
    return ev.pcr in tcg.PRIVATE_PCRS and ev.type not in tcg.DATA_KEPT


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
            assert y.data == b"", (vec.name, x.index)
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
    assert out["boot"]["measured_kernel_cmdline"] == "root=UUID=<uuid> rd.luks.uuid=luks-<uuid> ro"
    assert out["checks"][0] == {"detail": "root=UUID=<uuid> is fine", "evidence": {"<uuid>": ["x"]}}
    assert out["session_id"] == result["session_id"]                    # not on the line: shown as it is
    assert without_file_system_ids(result, "ro quiet") is result


@pytest.mark.parametrize("vec", VECTORS, ids=lambda p: p.name)
@pytest.mark.parametrize("mode", ["local", "remote"])
def test_no_check_reads_the_data_of_those_events(vec, mode):
    """Whatever the data of those events is (gone, random, another event's), every check says the same: so a later check
    that starts to read it fails here first, and the agent must then send it (security-invariants INV-22)."""
    import test_kernel_modules as T
    raw = _raw(vec)
    es = T.entries(vec) if (vec / "ima.bin").exists() else None
    if not (vec / "mok").is_dir():
        pytest.skip("no MOK variables in this vector")

    def results(log: bytes) -> dict:
        r = T.run(es, vec=vec, mode=mode, log=log)
        return {k: (c.status, c.detail, json.dumps(c.to_dict(), sort_keys=True)) for k, c in r.items() if k != "verdict"} | {
            "verdict": json.dumps(r["verdict"], sort_keys=True, default=str)}

    try:
        want = results(raw)
    except AttributeError:                              # the UKI vector has no GRUB command line for this helper
        pytest.skip("the helper cannot evaluate this vector")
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
    assert not [p for p in posted if p["url"].endswith("/evidence")]
