#!/usr/bin/env python3
"""Section 2.7 of the 1.0 edge cases: can the version before read what this one has written? UNIT.

    python3 evidence/edge-cases-1.0/tools/older_reads_newer.py DIR_OF_v0.1.6 DIR_OF_v0.1.7 DIR_OF_v0.1.8       (checked-out tags)

TGOS keeps four things of its own across a change of version: the list of failed versions (failed-updates.json, since 0.1.8), a saved
attestation (attestation/latest.json, with the attestation key next to it), and since 0.1.9 the notes last-start.json and kept-version.json,
which no older version has a program for. The first two are written by this tree here and read by the older versions' own programs."""
import importlib.machinery
import importlib.util
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tests")]
sys.dont_write_bytecode = True
import softboot  # noqa: E402
import softpc  # noqa: E402

work = Path(tempfile.mkdtemp(prefix="tgos-edge-"))


def program(path: Path):
    loader = importlib.machinery.SourceFileLoader("p", str(path))
    m = importlib.util.module_from_spec(importlib.util.spec_from_loader("p", loader))
    loader.exec_module(m)
    m.log = lambda prio, msg: print(f"      it logs ({prio}): {msg[:150]}")
    return m


def the_list(dirs):
    entries = []
    for kind in ("dies", "fails"):                                       # listed by the end of the count, and by greenboot's way back
        pc = softboot.PC({"A": "ok", "O": "ok", "N": kind}, ["A", "O"])
        written = {}
        pc.fu.save = lambda e, pc=pc: (written.update(list=e), pc.save_list(e))
        pc.start()
        pc.shut_down("N")
        while pc.start() != "healthy":
            pass
        entries.append(written["list"][0] | {"digest": softboot.digest(kind)})
    entries.append(entries[0] | {"digest": softboot.digest("left"), "by": "user"})                 # by `ujust tgos-updates back`
    new = program(ROOT / "image/files/usr/libexec/tgos/tgos-failed-updates")
    new.STATE = work / "failed-updates.json"
    new.save(entries)
    print(f"the list, written by this tree: {[(e.get('by'), e.get('why')) for e in entries]}")
    for d in dirs:
        prog = Path(d) / "image/files/usr/libexec/tgos/tgos-failed-updates"
        if not prog.exists():
            print(f"  {Path(d).name:12} has no such program: it does not read the list")
            continue
        old = program(prog)
        old.STATE = new.STATE
        print(f"  {Path(d).name:12} reads {len(old.load())} of {len(entries)} entries, all equal: {old.load() == entries}")


def the_attestation(dirs):
    maker = softpc.Maker(work / "maker")
    v = softpc.SoftVerifier(work / "v", maker).start()
    pc = softpc.SoftPC(work / "pc", maker).power_on()
    done = pc.attest(v.url, v.key)
    pc.config(v.url, v.key)
    print(f"an attestation, made and saved by this tree (exit code {done.returncode}: met_on_virtual_tpm)")
    latest = pc.disk / "var/attestation/latest.json"
    written = latest.read_bytes()
    for d in [*dirs, ROOT]:
        pc.src = Path(d) / "src"
        r = pc.tgos("verify-result", str(latest), "--public-key", v.key)
        said = next((ln for ln in (r.stdout + r.stderr).splitlines() if ln.strip()), "nothing")
        pc.helper("status")
        a = pc.snapshot().get("last_attestation") or {}
        verdict = ((a.get("result") or {}).get("verdicts") or {}).get("eac_linux_v2_platform_requirements", {}).get("state")
        print(f"  {Path(d).name:12} verify-result: {said[:100]} (exit code {r.returncode}); its status check takes over: {verdict}; "
              f"file unchanged: {latest.read_bytes() == written}")
    v.kill()
    pc.power_off()


the_list(sys.argv[1:])
the_attestation(sys.argv[1:])
