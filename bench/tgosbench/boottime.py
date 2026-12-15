"""Boot time of the machine this runs on, one record per boot, from what systemd itself measured.

This never restarts anything: it reads the boot that is running now. Do the restarts yourself (and say in the
record which kind each boot was); run `gameperf.py boot` once after each. The first boot after an update or an
installation does extra work (finalising a deployment, labelling files) and is a different kind of boot: record it
with --boot-kind and leave it out of the comparison.
"""
from __future__ import annotations

import re
import subprocess
import time
from pathlib import Path

from . import abtest, capture, setup_info
from .stats import summary

KIND = "boot"
_UNIT = {"us": 1e-6, "ms": 1e-3, "s": 1.0, "min": 60.0, "h": 3600.0, "d": 86400.0}


def parse_duration(text: str) -> float:
    """systemd's own spelling: '13.817s', '884ms', '100us', '1min 5.2s', '1h 2min 3s'."""
    total, seen = 0.0, False
    for v, u in re.findall(r"([\d.]+)\s*(us|ms|min|h|d|s)\b", text):
        total += float(v) * _UNIT[u]
        seen = True
    if not seen:
        raise ValueError(f"no duration in {text!r}")
    return round(total, 6)


def parse_analyze_time(text: str) -> dict:
    """`systemd-analyze time`. The sums are the ones the project already uses (bench/guest/bootinfo.py): the stages
    are what systemd prints, `kernel_initrd_s` is kernel plus initrd, `target_reached_s` is the userspace time until
    the named target."""
    d: dict = {"finished": "Startup finished in" in text}
    m = re.search(r"Startup finished in (.+?) = (.+?)\s*$", text, re.M)
    if m:
        for part in m.group(1).split(" + "):
            pm = re.fullmatch(r"\s*(.+?)\s*\((\w+)\)\s*", part)
            if pm:
                d[pm.group(2) + "_s"] = parse_duration(pm.group(1))
        d["total_s"] = parse_duration(m.group(2))
    else:   # a system without a boot loader or an initrd prints fewer stages, on one line without the total
        m1 = re.search(r"Startup finished in (.+?)\s*$", text, re.M)
        if m1:
            for part in m1.group(1).split(" + "):
                pm = re.fullmatch(r"\s*(.+?)\s*\((\w+)\)\s*", part)
                if pm:
                    d[pm.group(2) + "_s"] = parse_duration(pm.group(1))
            d["total_s"] = round(sum(v for k, v in d.items() if k.endswith("_s") and k != "total_s"), 6)
    t = re.search(r"(\S+\.target) reached after (.+?) in userspace", text)
    if t:
        d["target"] = t.group(1)
        d["target_reached_s"] = parse_duration(t.group(2))
    if "kernel_s" in d:
        d["kernel_initrd_s"] = round(d["kernel_s"] + d.get("initrd_s", 0.0), 6)
    return d


_UNIT_NAME = r"[\w@\\.:-]+\.(?:service|mount|target|socket|device|timer|path|slice|scope|swap|automount)"


def scrub_unit(name: str) -> str:
    """Unit names that carry a disk, a mount point, a user or a file system label are replaced; a service keeps its
    name but not its instance (`systemd-fsck@dev-disk-by\\x2duuid-....service` becomes `systemd-fsck@<instance>.service`).
    A mount or device unit names the machine's own storage (`run-media-NAME-LABEL.mount`), so only its kind stays."""
    base, _, suffix = name.rpartition(".")
    if suffix in ("mount", "automount", "device", "swap"):
        return f"<{suffix} unit>"
    if "@" in base:
        return base.split("@", 1)[0] + "@<instance>." + suffix
    return name


def scrub_units_in(text: str) -> str:
    return setup_info.scrub(re.sub(_UNIT_NAME, lambda m: scrub_unit(m.group(0)), text))


def parse_blame(text: str, n: int = 10) -> list[dict]:
    out = []
    for ln in text.splitlines():
        m = re.match(r"\s*(.+?)\s+(" + _UNIT_NAME + r")\s*$", ln)
        if m:
            try:
                out.append({"unit": scrub_unit(m.group(2)), "s": parse_duration(m.group(1))})
            except ValueError:
                pass
        if len(out) >= n:
            break
    return out


def collect(*, wait_s: float = 120.0, run=setup_info._run, sleep=time.sleep) -> dict:
    """The boot that is running now. Waits (bounded) until systemd says its startup has finished.
    Unit names are scrubbed (scrub_unit): a record of a boot may be committed."""
    deadline = time.monotonic() + wait_s
    analyze = None
    while True:
        analyze = run(["systemd-analyze", "time"], timeout=60)
        if analyze and "Startup finished in" in analyze:
            break
        if analyze is None and time.monotonic() > deadline:
            break
        if time.monotonic() > deadline:
            break
        sleep(2.0)
    rec: dict = {"systemd_analyze_raw": analyze}
    if analyze is None:
        rec["warnings"] = ["systemd-analyze did not answer: not a systemd machine, or no permission"]
        rec["metrics"] = {}
        return rec
    parsed = parse_analyze_time(analyze)
    rec["finished"] = parsed.pop("finished")
    rec["target"] = parsed.pop("target", None)
    rec["metrics"] = parsed
    rec["warnings"] = [] if rec["finished"] else ["systemd had not finished starting up (waited %d s): the numbers are partial" % wait_s]
    rec["system_state"] = run(["systemctl", "is-system-running"], any_rc=True)
    rec["blame_top10"] = parse_blame(run(["systemd-analyze", "blame", "--no-pager"]) or "")
    chain = run(["systemd-analyze", "critical-chain", "--no-pager"]) or ""
    rec["critical_chain"] = [scrub_units_in(x) for x in chain.splitlines()[:14]]
    failed = run(["systemctl", "--failed", "--plain", "--no-legend"]) or ""
    rec["failed_units"] = [scrub_unit(ln.split()[0]) for ln in failed.splitlines() if ln.strip()]
    bid = setup_info._read("/proc/sys/kernel/random/boot_id") or ""
    rec["boot_id8"] = bid.replace("-", "")[:8] or None
    up = (setup_info._read("/proc/uptime") or "0").split()[0]
    rec["uptime_min"] = round(float(up) / 60.0, 1)
    return rec


def record(out: str | Path, name: str, *, boot_kind: str, settings: dict, rec: dict, setup: dict, force: bool = False,
           notes: str = "") -> Path:
    """Add this boot to the group `out/name`. Refuses a boot that is recorded already, and a boot whose setup differs
    from the group's (a changed kernel or image is a different group), unless force."""
    gdir = Path(out) / name
    meta_path = gdir / "group.json"
    settings = {**settings, "boot_kind": boot_kind}
    if meta_path.exists():
        meta = capture.read_json(meta_path)
        for rj in (gdir / "runs").glob("run-*/run.json"):
            if rec.get("boot_id8") and capture.read_json(rj).get("boot_id8") == rec["boot_id8"] and not force:
                raise ValueError(f"boot {rec['boot_id8']} is recorded in {gdir} already (one record per boot)")
        probe = {"setup": setup, "settings": settings, "scene": meta.get("scene"), "kind": KIND, "design": meta.get("design")}
        diff = abtest.differences(meta, probe)
        if diff and not force:
            raise ValueError("this boot differs from the others in the group: " + ", ".join(diff) +
                             ". Use another group name for a changed setup (or --force and say why in --note)")
    else:
        lvl = setup_info.level_of(setup)
        design = {"wait_s": None, "runs_requested": None}
        meta = capture.new_group_meta(name=name, variant="boot", phase=None, scene="boot", design=design, settings=settings,
                                      env={}, inh={}, removed=[], command=[], setup=setup, level=lvl,
                                      invocation="boots", notes=notes)
        meta["kind"] = KIND
        capture.write_json(meta_path, meta)
    rd = capture.next_run_dir(gdir)
    run = {"run": int(rd.name.split("-")[1]), **rec, "recorded": capture.now_iso()}
    capture.write_json(rd / "run.json", run)
    capture.summarize_group(gdir)
    return rd
