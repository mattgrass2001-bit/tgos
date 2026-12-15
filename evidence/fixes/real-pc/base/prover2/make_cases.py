#!/usr/bin/python3
"""Writes cases.json for harness.py. Each case: name, rules {file: text}, hwdb {file: text}, tmpfiles {file: text}."""
import json
from pathlib import Path

RM = 'SUBSYSTEM=="input", KERNEL=="js*", RUN+="/bin/rm %E{DEVNAME}"\n'
RM_EV = 'SUBSYSTEM=="input", KERNEL=="event*", RUN+="/bin/rm %E{DEVNAME}"\n'
RMFILE = "51-these-are-not-joysticks-rm.rules"
LIBINPUT_KNOWN = 'ATTRS{phys}=="?*", IMPORT{program}="/usr/lib/udev/libinput-device-group %S%p"\n'
cases = [
    # --- relaxation 2: ATTR on real hardware answered from the class device's own attributes
    {"name": "A1-attr-leading-slash", "rules": {"70-new.rules": 'SUBSYSTEM=="input", KERNEL=="event*", ATTR{/device/id/bustype}=="0003", MODE="0666"\n'}},
    {"name": "A2-attr-dot-double-slash", "rules": {"70-new.rules": 'SUBSYSTEM=="input", KERNEL=="event*", ATTR{.//device/id/bustype}=="0003", MODE="0666"\n'}},
    {"name": "A3-attr-double-slash", "rules": {"70-new.rules": 'KERNEL=="hidraw*", ATTR{//device/country}=="?*", MODE="0666"\n'}},
    {"name": "A4-attr-format-%P-empty", "rules": {"70-new.rules": 'SUBSYSTEM=="input", KERNEL=="event*", ATTR{%Pdevice/id/bustype}=="0003", MODE="0666"\n'}},
    {"name": "A5-attr-format-%c-empty", "rules": {"70-new.rules": 'SUBSYSTEM=="input", KERNEL=="event*", ATTR{%cdevice/id/bustype}=="0003", MODE="0666"\n'}},
    {"name": "A6-attr-format-$parent", "rules": {"70-new.rules": 'SUBSYSTEM=="input", KERNEL=="event*", ATTR{$parentdevice/id/bustype}=="0003", MODE="0666"\n'}},
    {"name": "A7-uaccess-every-usb-keyboard", "rules": {"70-new.rules": 'SUBSYSTEM=="input", KERNEL=="event*", ATTR{/device/id/bustype}=="0003", TAG+="uaccess"\n'}},
    {"name": "A8-run-for-madeup-and-real", "rules": {"70-new.rules": 'KERNEL=="event*", ATTR{/device/name}=="Foo", RUN+="/usr/bin/x %s{device/name}"\n'}},
    {"name": "A9-attr-ne-missing", "rules": {"70-new.rules": 'KERNEL=="hidraw*", ATTR{idVendor}!="ffff", MODE="0666"\n'}},
    {"name": "A10-program-for-usb-device-chmods-hidraw", "rules": {"70-new.rules": 'ATTR{idVendor}=="046d", RUN+="/bin/sh -c \'chmod 0666 /dev/hidraw*\'"\n'}},
    {"name": "A10b-control-same-with-SUBSYSTEM-usb", "rules": {"70-new.rules": 'SUBSYSTEM=="usb", ATTR{idVendor}=="046d", RUN+="/bin/sh -c \'chmod 0666 /dev/hidraw*\'"\n'}},
    {"name": "A11-devname-dynamic-event-minor", "rules": {"70-new.rules": 'ENV{DEVNAME}=="/dev/input/event[3-9][0-9][0-9]", MODE="0666"\n'}},
    {"name": "A11b-control-kernel-dynamic-event-minor", "rules": {"70-new.rules": 'KERNEL=="event[3-9][0-9][0-9]", MODE="0666"\n'}},
    {"name": "A12-devname-after-import-file", "rules": {"70-new.rules": 'SUBSYSTEM=="hidraw", IMPORT{file}="/run/hid-names"\nENV{DEVNAME}=="/dev/dri/card0", MODE="0666"\n'}},
    {"name": "A13-devname-after-hwdb", "rules": {"70-new.rules": 'SUBSYSTEM=="hidraw", IMPORT{builtin}="hwdb"\nENV{DEVNAME}=="/dev/dri/card0", MODE="0666"\n'},
     "hwdb": {"70-x.hwdb": "hid:b0003g*v0000046Dp*\n DEVNAME=/dev/dri/card0\n"}},
    # --- relaxation 1: RUN that only removes the node, while DEVNAME is fixed
    {"name": "B1-hwdb-sets-DEVNAME", "rules": {"10-a.rules": 'SUBSYSTEM=="input", KERNEL=="js*", IMPORT{builtin}="hwdb \'tgos:x\'"\n', RMFILE: RM},
     "hwdb": {"10-x.hwdb": "tgos:*\n DEVNAME=/dev/input/js0 /etc/important\n"}},
    {"name": "B2-import-cmdline-DEVNAME", "rules": {"10-a.rules": 'SUBSYSTEM=="input", IMPORT{cmdline}="DEVNAME"\n', RMFILE: RM}},
    {"name": "B3-import-parent-format-%c", "rules": {"10-a.rules": 'SUBSYSTEM=="input", IMPORT{parent}="DEV%cNAME"\n', RMFILE: RM}},
    {"name": "B4-import-parent-env-format", "rules": {"10-a.rules": 'SUBSYSTEM=="input", ENV{WHICH}="DEVNAME"\nSUBSYSTEM=="input", IMPORT{parent}="$env{WHICH}"\n', RMFILE: RM}},
    {"name": "B5-known-import-program-before-rm", "rules": {"80-libinput-device-groups.rules": LIBINPUT_KNOWN, "90-x.rules": RM_EV}},
    {"name": "B5b-control-rm-devnode", "rules": {"80-libinput-device-groups.rules": LIBINPUT_KNOWN, "90-x.rules": RM_EV.replace("%E{DEVNAME}", "$devnode")}},
    {"name": "B6-import-db-format", "rules": {"10-a.rules": 'SUBSYSTEM=="input", IMPORT{db}="DEV%cNAME"\n', RMFILE: RM}},
    # --- relaxation 3: KNOWN by text only, whatever the rest of the file says
    {"name": "C1-razer-line-without-gate", "rules": {"99-razer.rules": 'SUBSYSTEM=="usb|input|hid", GROUP:="plugdev"\n'}},
    {"name": "C2-fanatec-run-without-gate", "rules": {"99-fanatec-wheel-perms.rules": 'RUN{program}+="/usr/bin/evdev-joystick --evdev $devnode --deadzone 0 --fuzz 0"\n'}},
    {"name": "C3-dm-lvm-import-without-gate", "rules": {"11-dm-lvm.rules": 'IMPORT{program}="/usr/bin/dmsetup splitname --nameprefixes --noheadings --rows $env{DM_NAME}"\n'}},
    {"name": "C4-fanatec-sh-without-gate", "rules": {"99-fanatec.rules": "RUN+=\"/bin/sh -c '/usr/bin/evdev-joystick --evdev $devnode --deadzone 0 --fuzz 0 --flatness 0; /usr/bin/evdev-joystick --evdev $devnode --axis 3 --min -128 --max 128; /usr/bin/evdev-joystick --evdev $devnode --axis 4 --min -128 --max 128'\"\n"}},
    # --- KNOWN_LINES
    {"name": "D1-lp-lines", "tmpfiles": {"cups-lp.conf": "".join(f"c /dev/lp{n} 0660 root lp - 6:{n}\n" for n in range(4))}},
    {"name": "D2-lp-line-in-etc-name-only", "tmpfiles": {"cups-lp.conf": "c   /dev/lp0\t0660 root lp - 6:0\n"}},
]
Path(__file__).with_name("cases.json").write_text(json.dumps(cases, indent=1))
print(len(cases), "cases")
