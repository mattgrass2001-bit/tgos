"""Planted faults for E-379 (D-181, TGOS-PRIV-1): each fault lets `tgos attest` or the verifier pass on data that names
the PC, or lets a check start to read data that is no longer sent, and must make tests/test_firmware_log_privacy.py fail.
A fault is one or more edits; each text to change must occur once in its file. Run from the repository's root:
python3 evidence/privacy/e379/tools/planted_faults.py ."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(sys.argv[1])
TCG, UEFI = "src/tgos/eventlog/tcg.py", "src/tgos/eventlog/uefi.py"
AGENT, SERVICE, MB = "src/tgos/agent/agent.py", "src/tgos/verifier/service.py", "src/tgos/policy/measured.py"
FAULTS = [
    # what the agent sends (tcg.py)
    ("the data of withheld events sent", [(TCG, "            data = b\"\"\n        elif ev.type in IMAGE_LOAD_TYPES:",
                                           "            data = ev.data\n        elif ev.type in IMAGE_LOAD_TYPES:")]),
    ("PCR 5 not private", [(TCG, "PRIVATE_PCRS = (1, 3, 5, 6)", "PRIVATE_PCRS = (1, 3, 6)")]),
    ("PCR 3 and 6 not private", [(TCG, "PRIVATE_PCRS = (1, 3, 5, 6)", "PRIVATE_PCRS = (1, 5)")]),
    ("naming types withheld only in the private PCRs",
     [(TCG, "    return ev.type in PRIVATE_TYPES or (ev.pcr in pcrs", "    return (ev.pcr in pcrs")]),
    ("the handoff tables not a naming type", [(TCG, "EV_EFI_HANDOFF_TABLES, EV_EFI_HANDOFF_TABLES2, ", "")]),
    ("a separator's data dropped", [(TCG, "DATA_KEPT = frozenset({EV_SEPARATOR, ", "DATA_KEPT = frozenset({")]),
    ("EV_NO_ACTION kept in the private PCRs", [(TCG, "DATA_KEPT = frozenset({EV_SEPARATOR, ",
                                                "DATA_KEPT = frozenset({EV_NO_ACTION, EV_SEPARATOR, ")]),
    ("a configuration variable's data dropped", [(TCG, "EV_EFI_ACTION, EV_EFI_VARIABLE_DRIVER_CONFIG, EV_EFI_VARIABLE_AUTHORITY,",
                                                  "EV_EFI_ACTION, EV_EFI_VARIABLE_AUTHORITY,")]),
    ("image device paths sent as they are", [(TCG, "            data = _without_device_ids(ev.data)", "            data = ev.data")]),
    ("the partition GUID kept", [(TCG, "            out[pos + 4:pos + 8] = data[pos + 4:pos + 8]",
                                  "            out[pos + 4:pos + 42] = data[pos + 4:pos + 42]")]),
    ("every node but a hard drive kept", [(TCG, "        if (typ, sub) in _PATH_NODES_SHOWN:", "        if (typ, sub) != (4, 1):")]),
    ("the rest of a broken path kept", [(TCG, "        if length < 4 or pos + length > end:\n            break",
                                         "        if length < 4 or pos + length > end:\n            out[pos:] = data[pos:]\n            break")]),
    ("what follows the end node kept", [(TCG, "        if typ == 0x7F and sub == 0xFF:\n            break",
                                         "        if typ == 0x7F and sub == 0xFF:\n            out[pos:] = data[pos:]\n            break")]),
    ("a device path longer than the event kept", [(TCG, "        return bytes(out)\n    end = 32 + dp_len",
                                                   "        return data\n    end = 32 + dp_len")]),
    ("short image data kept", [(TCG, "        return bytes(len(data))", "        return data")]),
    # the agent
    ("the agent sends the whole log", [(AGENT, "        return tcg.without_private_data(raw)", "        return raw")]),
    ("a log it cannot read is sent anyway",
     [(AGENT, "        raise AgentError(f\"the firmware's event log {path} cannot be read ({exc}); nothing was sent\") from exc",
       "        return raw")]),
    ("the log read after the session started",
     [(AGENT, "        event_log = firmware_log_to_send()       # before", "        event_log = None                         # before"),
      (AGENT, "event_log=event_log, uefi_variables=mok,", "event_log=firmware_log_to_send(), uefi_variables=mok,")]),
    # the signed result
    ("file-system UUIDs left in the result",
     [(SERVICE, "        result = without_file_system_ids(result, grub_text(log, mb))\n", "")]),
    ("only the kernel line read", [(SERVICE, "    texts = [e.data.decode(\"utf-8\", \"replace\") for e in (log.events if log is not None else []) if e.pcr == 8]",
                                    "    texts = []")]),
    ("one spelling hidden", [(SERVICE, "\"[0-9a-z-]*\" for i in sorted(ids)), re.I)", "\"[0-9a-z-]*\" for i in sorted(ids)))")]),
    ("a cut value left", [(SERVICE, "re.escape(i[:8]) + \"[0-9a-z-]*\"", "re.escape(i)")]),
    ("every UUID hidden, not only the PC's", [(SERVICE, "            return pattern.sub(HIDDEN_UUID, v)",
                                               "            return _UUID.sub(HIDDEN_UUID, v)")]),
    ("GRUB's search name not collected", [(SERVICE, "            ids |= {w.lower() for w in words if _VOLUME_ID.fullmatch(w)}",
                                           "            pass")]),
    ("the machine id not collected", [(SERVICE, "|\\bPARTUUID=|\\bmachine_id=)", "|\\bPARTUUID=)")]),
    # the device path text, and a check that starts to read withheld data
    ("the partition GUID shown", [(UEFI, "            parts.append(f\"HD({struct.unpack_from('<I', node, 0)[0]},GPT)\")",
                                   "            parts.append(f\"HD({struct.unpack_from('<I', node, 0)[0]},GPT,{guid_str(node[20:36])})\")")]),
    ("a check that reads the GPT event", [(MB, "        if ev.pcr == 11 and ev.type == tcg.EV_IPL:",
                                           "        if ev.type == tcg.EV_EFI_GPT_EVENT and len(ev.data) < 92:\n"
                                           "            mb.anomalies.append(\"GPT event without a header\")\n"
                                           "        if ev.pcr == 11 and ev.type == tcg.EV_IPL:")]),
]
TESTS = ["tests/test_firmware_log_privacy.py"]
caught = 0
for name, edits in FAULTS:
    originals = {}
    try:
        for rel, old, new in edits:
            path = ROOT / rel
            text = originals.setdefault(path, path.read_text()) if path not in originals else path.read_text()
            assert text.count(old) == 1, f"{name}: the text to change must occur once in {rel}"
            path.write_text(text.replace(old, new, 1))
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-x", *TESTS],
                           cwd=ROOT, env={"PYTHONPATH": "src", "PYTHONDONTWRITEBYTECODE": "1", "PATH": "/usr/bin:/bin"},
                           capture_output=True, text=True)
    finally:
        for path, text in originals.items():
            path.write_text(text)
    ok = r.returncode != 0
    caught += ok
    first = [line for line in r.stdout.splitlines() if line.startswith(("FAILED", "ERROR"))][:1]
    print(f"{'CAUGHT' if ok else 'MISSED'}: {name}  {first[0][:140] if first else ''}")
print(f"{caught}/{len(FAULTS)} planted faults caught")
