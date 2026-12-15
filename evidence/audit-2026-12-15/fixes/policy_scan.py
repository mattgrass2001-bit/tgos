"""Audit 2026-12-15, policy fixes: what do MB-1, MB-2, SB-1, SB-2, SB-3, K-1 and the verdict say for every event log that
is recorded in the repository?

Usage, from anywhere:  python3 -I policy_scan.py TREE [LOGS]
TREE is a checkout of the repository (src/ and data/ are enough). Its own src/ and data/ are used. The recorded logs are
read from LOGS, a checkout of the repository (default: TREE). Run it with the code before and after a change on the same
LOGS and compare the two outputs with diff: a line that differs is a log whose result changed.

Sources, each event log with what was recorded next to it:
  tests/vectors/*/eventlog.bin            MOK variables from mok/, runtime from runtime.txt, PCRs from quote.yaml
  tests/fixtures/eventlogs/*.bin.gz       nothing else is recorded: no MOK variables, no runtime, PCRs not recorded
  evidence/**/eventlog.bin                the lab's VM phases: the binding from measured-boot.json; MokListRT is the
                                          recorded file (anywhere in the repository) whose SHA-256 equals the log's
                                          PCR 14 MokList measurement, if there is one
  evidence/**/*.json with "event_log"     whole evidence as an agent sent it: quoted PCRs, MOK variables, runtime
Every log is judged as the verifier judges a remote attestation of a virtual TPM whose EK chain, AK and quote verified,
with the IMA seal taken as "ok"; neither depends on the policy code that this scan compares. MB-1 passes when the log's
replay equals the recorded PCRs (or when measured-boot.json recorded that it did); a log without recorded PCRs is taken
as bound and marked so. Each line gives the status of each check and the first 10 hex digits of the SHA-256 of its
detail, so that a changed wording shows too.

A second line per log, "facts:", is read from the log by this script itself, the same way for every tree: the PCR 7 events
that the fix for SB-1 newly counts as unexplained (a separator that is not the first or not zero, a configuration or SPDM
device policy event after the separator or repeated), the well-known roles of every certificate authority logged after
shim's SbatLevel (SB-2), and the MokListRT entries whose key has the role shim-vendor-db (SB-4).
"""
import gzip
import hashlib
import json
import sys
from pathlib import Path

TREE = Path(sys.argv[1]).resolve()
LOGS = Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else TREE
sys.path.insert(0, str(TREE / "src"))
sys.dont_write_bytecode = True

from tgos.eventlog import tcg, uefi  # noqa: E402
from tgos.evidence import REQUIRED_BOUND_PCRS, Evidence  # noqa: E402
from tgos.policy import measured  # noqa: E402
from tgos.policy.checks import EvalContext, RuntimeState, eac_v2_verdict, evaluate  # noqa: E402
from tgos.policy.wellknown import WellKnownKeys  # noqa: E402

CHECKS = ("MB-1", "MB-2", "SB-1", "SB-2", "SB-3", "K-1")
MOK_FILES = ("MokListRT", "MokListXRT", "MokListTrustedRT")
WK = WellKnownKeys.load(TREE / "data" / "wellknown-keys")


def quote_yaml_pcrs(path: Path) -> dict[int, bytes] | None:
    """SHA-256 PCR values from a vector's quote.yaml (tpm2_checkquote output, "N : 0x..."), without a YAML library."""
    if not path.exists():
        return None
    out, bank = {}, None
    for line in path.read_text().splitlines():
        s = line.strip()
        if s.endswith(":") and s[:-1] in ("sha1", "sha256", "sha384"):
            bank = s[:-1]
        elif bank == "sha256" and ":" in s and s.split(":", 1)[0].strip().isdigit():
            k, v = (x.strip() for x in s.split(":", 1))
            out[int(k)] = int(v, 0).to_bytes(32, "big")
        elif not line.startswith(" "):
            bank = None
    return out or None


def bound(raw: bytes, pcrs: dict[int, bytes] | None) -> tuple[bool, str]:
    if pcrs is None:
        return True, "PCRs not recorded: taken as bound"
    replay = tcg.parse(raw).replay("sha256")
    bad = [p for p in REQUIRED_BOUND_PCRS if p in pcrs and replay.get(p) != pcrs[p]]
    missing = [p for p in REQUIRED_BOUND_PCRS if p not in pcrs]
    return (not bad and not missing), (f"replay differs in PCR {bad}" if bad else
                                       f"PCRs {missing} not recorded" if missing else "replay equals the recorded PCRs")


def vector_runtime(path: Path) -> dict:
    """runtime.txt as lab/guest/capture-vectors.sh writes it (the same reading as tests/test_bootpath_r4.py runtime())."""
    if not path.exists():
        return {}
    kernel, cmdline, lockdown, lsm = (path.read_text().splitlines() + [""] * 4)[:4]
    level = lockdown.split("[", 1)[1].split("]", 1)[0] if "[" in lockdown else None
    return {"kernel_release": kernel, "proc_cmdline": cmdline, "lockdown": level, "lsm": lsm.split(","),
            "virtualization": "kvm"}


def recorded_mok_lists() -> dict[str, bytes]:
    out = {}
    for p in sorted(LOGS.glob("tests/vectors/*/mok/MokListRT")) + sorted(LOGS.glob("evidence/**/*MokListRT*.bin")):
        raw = p.read_bytes()
        out.setdefault(hashlib.sha256(raw).hexdigest(), raw)
    return out


def sources():
    for d in sorted(LOGS.glob("tests/vectors/*/")):
        if (d / "eventlog.bin").exists():
            mv = {n: (d / "mok" / n).read_bytes() for n in MOK_FILES if (d / "mok" / n).exists()}
            yield d / "eventlog.bin", (d / "eventlog.bin").read_bytes(), quote_yaml_pcrs(d / "quote.yaml"), mv, \
                vector_runtime(d / "runtime.txt")
    for p in sorted(LOGS.glob("tests/fixtures/eventlogs/*.bin.gz")):
        yield p, gzip.decompress(p.read_bytes()), None, {}, {}
    moks = recorded_mok_lists()
    for p in sorted(LOGS.glob("evidence/**/eventlog.bin")):
        raw = p.read_bytes()
        rec = p.parent / "measured-boot.json"
        pcrs = None
        if rec.exists():
            doc = json.loads(rec.read_text())
            pcrs = {int(k): bytes.fromhex(v) for k, v in (doc.get("tpm_pcrs_sha256") or {}).items()} or None
        mb = measured.interpret(tcg.parse(raw), bound_pcrs=set(REQUIRED_BOUND_PCRS))
        want = mb.mok_event_digests.get("MokList")
        mv = {"MokListRT": moks[want]} if want in moks else {}
        yield p, raw, pcrs, mv, {}
    for p in sorted(LOGS.glob("evidence/**/*.json")):
        text = p.read_bytes()
        if b'"event_log"' not in text:
            continue
        try:
            ev = Evidence.from_json(text)
        except ValueError:
            continue
        if not ev.event_log:
            continue
        yield p, ev.event_log, ev.quoted_pcrs.get("sha256"), dict(ev.uefi_variables), dict(ev.runtime)


TOTALS = {"PCR 7 authority events": 0, "of them before the first PCR 7 separator": 0}
CONFIG_NAMES: dict[str, int] = {}


def facts(raw: bytes, mv: dict) -> str:
    """What the log and its MokListRT hold of the shapes the policy fixes of 2026-12-15 are about (see the docstring)."""
    skipped, seps, config, policy = [], 0, set(), set()
    authorities, sbat_seen = [], False
    for ev in tcg.parse(raw).by_pcr(7):
        v = ev.decoded if isinstance(ev.decoded, uefi.VariableData) else None
        if ev.type in (tcg.EV_EFI_VARIABLE_AUTHORITY, tcg.EV_EFI_SPDM_DEVICE_AUTHORITY):
            TOTALS["PCR 7 authority events"] += 1
            TOTALS["of them before the first PCR 7 separator"] += not seps
        if ev.type == tcg.EV_EFI_VARIABLE_DRIVER_CONFIG and v is not None:
            CONFIG_NAMES[v.name] = CONFIG_NAMES.get(v.name, 0) + 1
        if ev.type == tcg.EV_SEPARATOR:
            seps += 1
            if seps > 1 or ev.data not in (b"\x00\x00\x00\x00", b""):
                skipped.append(f"#{ev.index} separator")
        elif ev.type == tcg.EV_EFI_VARIABLE_DRIVER_CONFIG and v is not None:
            if seps or v.name in config:
                skipped.append(f"#{ev.index} config '{v.name}'")
            config.add(v.name)
        elif ev.type == tcg.EV_EFI_SPDM_DEVICE_POLICY and v is not None:
            if seps or v.name in policy:
                skipped.append(f"#{ev.index} SPDM policy")
            policy.add(v.name)
        elif ev.type == tcg.EV_EFI_VARIABLE_AUTHORITY and v is not None:
            if v.name == "SbatLevel":
                sbat_seen = True
            elif sbat_seen:
                a = measured._cert_authority(v.name, v.data)
                k = WK.match(a.spki_sha256) if a.spki_sha256 else None
                authorities.append(f"#{ev.index} {v.name}:{'+'.join(k.roles) if k else 'unknown'}")
    leaves = "n/a"
    if "MokListRT" in mv:
        try:
            moks = measured.mok_certificates(mv["MokListRT"])
            leaves = str(sum(1 for a in moks if a.spki_sha256 and WK.has_role(a.spki_sha256, "shim-vendor-db")))
            leaves += f" of {len(moks)}"
        except uefi.UEFIParseError as exc:
            leaves = f"unreadable ({exc})"
    return (f"skipped PCR 7 events: {', '.join(skipped) or 'none'}; authorities after SbatLevel: "
            f"{', '.join(authorities) or 'none'}; shim-vendor-db leaves in MokListRT: {leaves}")


def judge(raw: bytes, pcrs, mv: dict, runtime: dict) -> tuple[dict, str, str]:
    log_bound, how = bound(raw, pcrs)
    mb = measured.interpret(tcg.parse(raw), bound_pcrs=set(REQUIRED_BOUND_PCRS) if log_bound else set(), shims=WK.shims)
    rt = RuntimeState(**{k: v for k, v in runtime.items() if k in RuntimeState.__dataclass_fields__})
    ctx = EvalContext(mode="remote", tpm_trust="virtual", ek_ok=True, ak_bound=True, quote_ok=True, log_bound=log_bound,
                      log_detail="" if log_bound else how, mok_binding=measured.bind_mok_variables(mb, mv),
                      mok_variables=mv, boot_seal="ok")
    checks = evaluate(mb, rt, WK, ctx)
    by = {c.id: c for c in checks}
    return by, eac_v2_verdict(checks)["state"], how


n = 0
states: dict[str, int] = {}
for path, raw, pcrs, mv, runtime in sources():
    rel = path.relative_to(LOGS)
    try:
        by, verdict, how = judge(raw, pcrs, mv, runtime)
    except Exception as exc:  # noqa: BLE001 - the scan reports a crash instead of stopping
        print(f"{rel}: CRASH {type(exc).__name__}: {exc}")
        continue
    n += 1
    cols = " ".join(f"{i}={by[i].status}/{hashlib.sha256(by[i].detail.encode()).hexdigest()[:10]}" if i in by
                    else f"{i}=absent" for i in CHECKS)
    print(f"{rel}: {cols} verdict={verdict} [{how}; MOK variables: {','.join(sorted(mv)) or 'none'}; "
          f"runtime: {'recorded' if runtime else 'none'}]")
    print(f"{rel}: facts: {facts(raw, mv)}")
    states[verdict] = states.get(verdict, 0) + 1
print("SUMMARY:", n, "event logs;", ", ".join(f"{v} {k}" for k, v in sorted(states.items())))
print("SUMMARY:", "; ".join(f"{k}: {v}" for k, v in TOTALS.items()), "(SbatLevel and MokSBState included)")
print("SUMMARY: PCR 7 configuration events by name:", ", ".join(f"{k} {v}" for k, v in sorted(CONFIG_NAMES.items())))
