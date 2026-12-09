#!/usr/bin/env python3
"""Skeptic D4BP-6: the verdict for the line that live_pull_why.txt shows to work (enforcing=0 + systemd.pull=...file://), and for what root
does without any word. REAL Verifier, honest sealed boot, simulated (VIRTUAL) TPM, PM-2 facts honest."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent / "rerun"))
import h
F = "systemd.pull=tar,sysext,verify=no,runtime=yes:x:file:///var/tmp/x.tar"
for label, words in (("genuine protected line (an extension in /var/lib/extensions needs no word)", []), ("+ enforcing=0", ["enforcing=0"]), ("+ systemd.pull=...file://", [F]),
                     ("+ enforcing=0 systemd.pull=...file://", ["enforcing=0", F]), ("+ systemd.set_credential=import.pull:...", ["systemd.set_credential=import.pull:tar,sysext"]),
                     ("+ rd.systemd.pull=...", ["rd.systemd.pull=raw,machine,verify=no,blockdev:image:http://192.0.2.1/i.raw"])):
    v, c = h.show(f"{label:78}", h.remote((), words), ("K-6", "PM-2"))
    if words and c["K-6"]["status"] == "warn":
        print("     K-6:", c["K-6"]["detail"][:260])
