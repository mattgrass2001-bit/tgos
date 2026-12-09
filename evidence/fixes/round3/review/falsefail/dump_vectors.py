"""Dump the policy-relevant events (PCR 4, 5, 7, 8, 9, 14) of every genuine vector, plus measured.interpret() facts.
Usage: PYTHONPATH=src python3 dump_vectors.py [vector ...]"""
import hashlib
import sys
from pathlib import Path

from tgos.eventlog import tcg, uefi
from tgos.policy import measured

ROOT = Path(__file__).resolve().parents[5]
VEC = ROOT / "tests" / "vectors"


def show(name):
    raw = (VEC / name / "eventlog.bin").read_bytes()
    log = tcg.parse(raw)
    print(f"===== {name}: {len(log.events)} events, banks {log.algorithms}, spec {log.spec_version}")
    for ev in log.events:
        if ev.pcr not in (4, 5, 7, 8, 9, 14) and ev.type != tcg.EV_SEPARATOR:
            continue
        d = ev.digests.get("sha256", b"").hex()[:16]
        if isinstance(ev.decoded, uefi.VariableData):
            what = f"{ev.decoded.name} ({len(ev.decoded.data)} B)"
        elif isinstance(ev.decoded, uefi.ImageLoadEvent):
            what = ev.decoded.device_path[:110]
        elif ev.type in (tcg.EV_IPL, tcg.EV_EFI_ACTION, tcg.EV_ACTION):
            what = repr(ev.text()[:140])
        elif ev.type == tcg.EV_EVENT_TAG:
            what = f"tag {ev.decoded}"[:120]
        else:
            what = f"{len(ev.data)} B"
        print(f"  #{ev.index:3d} PCR{ev.pcr:2d} {ev.type_name:34s} {d} {what}")
    mb = measured.interpret(log)
    print("  -- interpret: bootloader", mb.bootloader, "kernel_loads", mb.kernel_loads, "kernel_image", mb.kernel_image)
    print("     boot_apps", [(a.index, a.sha256[:12], a.path[-40:]) for a in mb.boot_apps])
    print("     initrd", mb.initrd_images)
    print("     anomalies", mb.anomalies)
    print("     pcr9_foreign", mb.pcr9_foreign, "mok", list(mb.mok_event_digests))
    print("     authorities", [(a.variable, a.index, a.subject[:40]) for a in mb.authorities])
    if mb.kernel_cmdline:
        print("     cmdline", mb.kernel_cmdline.raw[:400])


for n in sys.argv[1:] or sorted(p.name for p in VEC.iterdir() if p.is_dir()):
    show(n)
