#!/usr/bin/python3
"""Which values does systemd take for yes and no? Ask parse_boolean() in the base's own libsystemd-shared, and compare it with what PM-1 says of systemd.import_credentials=.

    PYTHONPATH=src python3 yes-or-no-in-systemd.py BASE     (as root: it runs the base's Python in a chroot; exit 0: both agree each time)
"""
import json
import subprocess
import sys

from tgos.policy import cmdline

VALUES = ["0", "no", "n", "false", "f", "off", "OFF", "No", "1", "yes", "y", "true", "t", "on", "ON", "nope", "", "2", "00", "NO "]
ASK = """import ctypes, glob, json, sys
library = ctypes.CDLL(glob.glob("/usr/lib64/systemd/libsystemd-shared-*.so")[0])
print(json.dumps([library.parse_boolean(v.encode()) for v in json.loads(sys.argv[1])]))"""
answers = json.loads(subprocess.run(["chroot", sys.argv[1], "/usr/bin/python3", "-I", "-c", ASK, json.dumps(VALUES)], check=True, capture_output=True, text=True).stdout)
agree = True
print(f"{'systemd.import_credentials=':<30}{'systemd says':<16}{'PM-1, which wants no':<22}")
for value, answer in zip(VALUES, answers):
    missing = bool(cmdline.missing_words([f"systemd.import_credentials={value}"], ["systemd.import_credentials=no"]))
    agree &= missing == (answer != 0)
    print(f"{value!r:<30}{'no' if answer == 0 else 'yes' if answer == 1 else f'refused ({answer})':<16}{'missing' if missing else 'there':<22}")
print("systemd and PM-1 agree." if agree else "THEY DO NOT AGREE.")
sys.exit(not agree)
