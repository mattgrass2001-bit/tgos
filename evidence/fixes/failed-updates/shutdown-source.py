#!/usr/bin/python3 -I
"""E-132: what happens when the PC shuts down while the daily update runs, read in the source of the versions in the 0.1.8 base (ostree
2026.4, rpm-ostree 2026.3, uupd 1.5.9, systemd 262: evidence/M4/0.1.8/base/logs/compare/userspace.txt).

    python3 -I evidence/fixes/failed-updates/shutdown-source.py fetch DIR     download the files below into DIR
    python3 -I evidence/fixes/failed-updates/shutdown-source.py check DIR     print each fact with the line it rests on

The output of `check` is shutdown-source.txt. It exits 1 if a fact does not hold. A fact whose pattern starts with "!" holds when
the file has no such line.
"""
import re
import sys
import urllib.request
from pathlib import Path

RAW = "https://raw.githubusercontent.com"
FILES = {
    "ostree-finalize-staged.service": f"{RAW}/ostreedev/ostree/v2026.4/src/boot/ostree-finalize-staged.service",
    "ostree-sysroot-deploy.c": f"{RAW}/ostreedev/ostree/v2026.4/src/libostree/ostree-sysroot-deploy.c",
    "rpm-ostreed.service": f"{RAW}/coreos/rpm-ostree/v2026.3/src/daemon/rpm-ostreed.service",
    "rpmostreed-transaction.cxx": f"{RAW}/coreos/rpm-ostree/v2026.3/src/daemon/rpmostreed-transaction.cxx",
    "rpmostreed-daemon.cxx": f"{RAW}/coreos/rpm-ostree/v2026.3/src/daemon/rpmostreed-daemon.cxx",
    "rpmostree-builtin-status.cxx": f"{RAW}/coreos/rpm-ostree/v2026.3/src/app/rpmostree-builtin-status.cxx",
    "uupd.service": f"{RAW}/ublue-os/uupd/v1.5.9/uupd.service",
    "basic.target": f"{RAW}/systemd/systemd/v262/units/basic.target",
    "systemd.service.xml": f"{RAW}/systemd/systemd/v262/man/systemd.service.xml",
    "systemd.target.xml": f"{RAW}/systemd/systemd/v262/man/systemd.target.xml",
    "systemd.unit.xml": f"{RAW}/systemd/systemd/v262/man/systemd.unit.xml",
}
# (what it shows, file, a regular expression that must match one line of it, or with "!" in front: that no line may match)
FACTS = [
    ("ostree writes a loaded update into the boot menu when ostree-finalize-staged.service stops", "ostree-finalize-staged.service",
     r"^ExecStop=/usr/bin/ostree admin finalize-staged"),
    ("... and that unit is ordered before basic.target", "ostree-finalize-staged.service", r"^Before=basic\.target final\.target"),
    ("basic.target keeps systemd's default dependencies", "basic.target", r"!^DefaultDependencies=no"),
    ("systemd: a target gains Conflicts= and Before= on shutdown.target (so basic.target is stopped at a shutdown)",
     "systemd.target.xml", r"Target units automatically gain <varname>Conflicts=</varname>\n\s+and <varname>Before=</varname> dependencies against"),
    ("uupd.service keeps systemd's default dependencies", "uupd.service", r"!^DefaultDependencies=no"),
    ("systemd: a service is ordered After=basic.target and stopped at a shutdown", "systemd.service.xml",
     r"a dependency of type <varname>After=</varname> on\n\s+<filename>basic\.target</filename> as well as dependencies of type <varname>Conflicts=</varname> and"),
    ("systemd: at a shutdown the order is the inverse of the start (uupd stops, with its ExecStopPost=, before basic.target, which "
     "stops before ostree-finalize-staged.service)", "systemd.unit.xml",
     r"When two units with an ordering dependency between them are shut down, the inverse of the"),
    ("rpm-ostreed.service keeps systemd's default dependencies (stopped at a shutdown)", "rpm-ostreed.service", r"!^DefaultDependencies=no"),
    ("... and has no ordering of its own against the updater", "rpm-ostreed.service", r"!^(After|Before)="),
    ("rpm-ostree cancels a transaction only if its client goes away before it started", "rpmostreed-transaction.cxx",
     r'"client disconnected before calling Start; cancelling transaction"'),
    ("rpm-ostree's service ends by itself 60 s after its last client and transaction, by default", "rpmostreed-daemon.cxx",
     r'get_config_uint64 \(config, "IdleExitTimeout", 60\)'),
    ("rpm-ostree status --json names the active transaction, or null", "rpmostree-builtin-status.cxx",
     r'json_builder_set_member_name \(builder, "transaction"\);'),
    ("ostree: a staged deployment whose finalization is locked is not written into the boot menu (not used here)",
     "ostree-sysroot-deploy.c", r'"Not finalizing; deployment is locked for finalization"'),
]


def main(argv: list[str]) -> int:
    if len(argv) != 3 or argv[1] not in ("fetch", "check"):
        print(__doc__, file=sys.stderr)
        return 2
    d = Path(argv[2])
    if argv[1] == "fetch":
        d.mkdir(parents=True, exist_ok=True)
        for name, url in FILES.items():
            with urllib.request.urlopen(url, timeout=60) as r:
                (d / name).write_bytes(r.read())
        return 0
    ok = True
    print("# ostree 2026.4, rpm-ostree 2026.3, uupd 1.5.9, systemd 262 (raw.githubusercontent.com at those tags), read by shutdown-source.py.")
    for name, url in FILES.items():
        print(f"# {name}: {url}")
    for what, name, pattern in FACTS:
        text = (d / name).read_text()
        absent = pattern.startswith("!")
        pat = pattern[1:] if absent else pattern
        hits = [(text[:m.start()].count("\n") + 1, m.group(0).splitlines()[0].strip()) for m in re.finditer(pat, text, re.M)]
        holds = not hits if absent else bool(hits)
        ok &= holds
        print(f"{'holds' if holds else 'NOT SO'}: {what}" + (f" (no line matches {pat!r})" if absent and holds else ""))
        for n, ln in ([] if absent and holds else hits[:2]):
            print(f"    {name}:{n}: {ln[:150]}")
    print("all hold" if ok else "NOT ALL HOLD")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
