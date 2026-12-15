"""Run one udev-check.py on rules that ask for a property which an earlier rule, the hardware database, the boot line or a file gives to every input device (base F1 follow-up).
usage: broad-cases.py <udev-check.py> <scratch folder>"""
import importlib.util, sys, shutil
from pathlib import Path
spec = importlib.util.spec_from_file_location("uc", sys.argv[1]); uc = importlib.util.module_from_spec(spec); spec.loader.exec_module(uc)
base = Path(sys.argv[2])
cases = [
  ("evdev:input:b*\n ID_FOO=1\n", 'SUBSYSTEM=="input", KERNEL=="event*", ENV{ID_FOO}=="1", TAG+="uaccess"'),
  ("# all\nevdev:input:b*\n# a comment\n ID_FOO=1\n", 'SUBSYSTEM=="input", IMPORT{builtin}="hwdb"\nSUBSYSTEM=="input", KERNEL=="event*", ENV{ID_FOO}=="1", TAG+="uaccess"'),
  ("evdev:input:b0003v046Dp*\n ID_FOO=1\n", 'SUBSYSTEM=="input", IMPORT{builtin}="hwdb"\nSUBSYSTEM=="input", KERNEL=="event*", ENV{ID_FOO}=="1", TAG+="uaccess"'),
  ("x:*\n A=1\n", 'SUBSYSTEM=="input", ENV{ID_VID}="$attr{id/vendor}"\nSUBSYSTEM=="input", KERNEL=="event*", ENV{ID_VID}=="046d", TAG+="uaccess"'),
  ("x:*\n A=1\n", 'SUBSYSTEM=="input", ATTRS{idVendor}=="046d", ENV{ID_FOO}="1"\nSUBSYSTEM=="input", KERNEL=="event*", ENV{ID_FOO}=="1", TAG+="uaccess"'),
  ("x:*\n A=1\n", 'SUBSYSTEM=="input", ENV{ID_FOO}="1"\nSUBSYSTEM=="input", KERNEL=="event*", ENV{ID_FOO}=="1", TAG+="uaccess"'),
  ("x:*\n A=1\n", 'SUBSYSTEM=="input", KERNEL=="event*", ENV{ID_FOO}=="1", TAG+="uaccess"'),
  ("x:*\n A=1\n", 'SUBSYSTEM=="input", KERNEL=="event*", ENV{ID_FOO}=="?*", RUN+="/usr/bin/x"'),
]
for n, (hwdb, rule) in enumerate(cases):
    root = base / str(n); shutil.rmtree(root, ignore_errors=True)
    (root / "usr/lib/udev/rules.d").mkdir(parents=True); (root / "usr/lib/udev/hwdb.d").mkdir(parents=True)
    (root / "usr/lib/udev/hwdb.d/1.hwdb").write_text(hwdb); (root / "usr/lib/udev/rules.d/70-new.rules").write_text(rule + "\n")
    print(repr(hwdb), repr(rule), "->", uc.check(root) or "passed")
for n, rule in enumerate(['SUBSYSTEM=="input", IMPORT{cmdline}="tgos.foo"\nSUBSYSTEM=="input", KERNEL=="event*", ENV{tgos.foo}=="1", TAG+="uaccess"',
                          'SUBSYSTEM=="input", IMPORT{file}="/etc/x.env"\nSUBSYSTEM=="input", KERNEL=="event*", ENV{ID_BAR}=="1", TAG+="uaccess"',
                          'SUBSYSTEM=="input", IMPORT{builtin}="input_id"\nSUBSYSTEM=="input", ENV{ID_INPUT_JOYSTICK}=="?*", TAG+="uaccess"']):
    root = base / f"i{n}"; shutil.rmtree(root, ignore_errors=True)
    (root / "usr/lib/udev/rules.d").mkdir(parents=True); (root / "usr/lib/udev/hwdb.d").mkdir(parents=True)
    (root / "usr/lib/udev/hwdb.d/1.hwdb").write_text("x:*\n A=1\n"); (root / "usr/lib/udev/rules.d/70-new.rules").write_text(rule + "\n")
    print(repr(rule), "->", uc.check(root) or "passed")
