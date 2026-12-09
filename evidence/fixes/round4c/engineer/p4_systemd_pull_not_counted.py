#!/usr/bin/env python3
"""systemd.pull= on the PROTECTED line (the image's systemd-import-generator honours it: p4_systemd_pull_generator.txt)."""
import h
print("== protected line, REAL Verifier, honest sealed boot, PM-2 facts honest (VIRTUAL TPM)")
for w in ("mount.usr=/dev/sdb1", "systemd.mount-extra=/dev/sdb1:/usr/libexec/tgos", "systemd.set_credential=import.pull:x",
          "systemd.pull=tar,sysext,verify=no,runtime=yes:x:http://192.0.2.1/x.tar",
          "systemd.pull=tar,confext,verify=no:y:file:///var/tmp/y.tar",
          "rd.systemd.pull=raw,machine,verify=no,blockdev:image:http://192.0.2.1/image.raw"):
    v, c = h.show("  + " + w[:54], h.remote((), [w]), ("K-6", "PM-2", "PM-1"))
