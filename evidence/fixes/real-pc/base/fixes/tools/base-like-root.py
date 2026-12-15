#!/usr/bin/python3
"""Make a folder with the udev rules and tmpfiles.d lines that the record shows of the base of 0.1.8, for udev-check.py.

The base itself cannot be downloaded here. So the folder holds what can be had:
  * systemd v262.2's own rules.d, hwdb.d and tmpfiles.d (the base has systemd 262.2; Fedora may patch them), fetched from systemd's repository by the caller into SYSTEMD;
  * the files of the package logitech-trueforce, as evidence/fixes/real-pc/base/wheel-package.txt shows them, with TGOS's 71-logi-ffb-uhid.rules in place of the base's;
  * the five lines of the base that give /dev/uinput to the person at the screen (wheel-package.txt);
  * every rule that udev-check.py of 0.1.8 (commit edd09dc) names in KNOWN, which quotes the base's rule as it stands there.
What else the base has (Bazzite's and its packages' other rules and hwdb files, Fedora's changes) is not in it.

usage: base-like-root.py SYSTEMD REPO OLD_CHECK DEST
"""
import importlib.util
import re
import sys
from pathlib import Path

systemd, repo, old, dest = (Path(a) for a in sys.argv[1:5])
VALUES = {"TTY_MODE": "0620", "GROUP_RENDER_MODE": "0666", "DEV_KVM_MODE": "0666", "BINDIR": "/usr/bin", "LIBEXECDIR": "/usr/lib/systemd",
          "SYSTEMCTL_BINARY_PATH": "/usr/bin/systemctl", "ROOTLIBEXECDIR": "/usr/lib/systemd", "SBINDIR": "/usr/sbin"}


def render(text: str) -> str:
    """systemd's Jinja templates, with every {% if %} taken as true (Fedora builds with logind, ACL, blkid and backlight)."""
    text = re.sub(r"\{%[^%]*%\}\n?", "", text)
    return re.sub(r"\{\{\s*(\w+)\s*\}\}", lambda m: VALUES.get(m[1], "/usr/lib/" + m[1].lower()), text)


rules, tmpfiles = dest / "usr/lib/udev/rules.d", dest / "usr/lib/tmpfiles.d"
rules.mkdir(parents=True, exist_ok=True)
tmpfiles.mkdir(parents=True, exist_ok=True)
for f in sorted((systemd / "rules").iterdir()):
    (rules / f.name.removesuffix(".in")).write_text(render(f.read_text()))
for f in sorted((systemd / "tmpfiles").iterdir()):
    (tmpfiles / f.name.removesuffix(".in")).write_text(render(f.read_text()))
hwdb = dest / "usr/lib/udev/hwdb.d"
hwdb.mkdir(parents=True, exist_ok=True)
for f in sorted((systemd / "hwdb").iterdir()):
    (hwdb / f.name).write_text(f.read_text())

record = (repo / "evidence/fixes/real-pc/base/wheel-package.txt").read_text().split("=================== the base of 0.1.7")[0]
for name, body in re.findall(r"^--- /usr/lib/udev/rules\.d/(\S+)\n(.*?)(?=^--- |^## )", record, re.M | re.S):
    if name != "71-logi-ffb-uhid.rules":
        (rules / name).write_text(body)
(rules / "71-logi-ffb-uhid.rules").write_text((repo / "image/files/usr/lib/udev/rules.d/71-logi-ffb-uhid.rules").read_text())
for name, line in re.findall(r"^/usr/lib/udev/rules\.d/(\S+?):\d+:(.*uinput.*)$", record, re.M):
    f = rules / name
    if line not in (f.read_text() if f.exists() else ""):
        f.write_text((f.read_text() if f.exists() else "") + line + "\n")

spec = importlib.util.spec_from_file_location("old_check", old)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
for name, text in module.KNOWN:
    f = rules / name
    have = f.read_text() if f.exists() else ""
    if text not in [r[2] for r in module.rules(dest) if r[0].name == name]:
        f.write_text(have + text + "\n")
print(f"{dest}: {len(list(rules.iterdir()))} rule files, {len(list(tmpfiles.iterdir()))} tmpfiles.d files")
