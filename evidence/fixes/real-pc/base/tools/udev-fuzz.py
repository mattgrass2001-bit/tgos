"""Lab VM only: does image/build/udev-check.py find everything that the real udev does? udev-fuzz.py CHECK.py CASES [SEED]

Makes a keyboard, a mouse and a game controller with /dev/uinput and a HID keyboard with /dev/uhid. Then it writes random rule files and asks `udevadm test`, which decides like the
real udev but carries nothing out: which rights, tags and programs does each of these devices get? What udev really gives away, or really runs for a device from /dev/uinput, the check
must report. The other way round it may report more than that ("maybe counts as yes"). Runs in mount namespaces of its own, with empty folders in the place of the system's rules."""
import fcntl
import importlib.util
import json
import multiprocessing
import os
import random
import struct
import subprocess
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path

spec = importlib.util.spec_from_file_location("udev_check", sys.argv[1])
uc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(uc)
KINDS, MADE = {d.what: d for d in (*uc.NODES, *uc.MADE)}, tuple(d.what for d in uc.MADE)
HID = bytes.fromhex("05010906a101050719e029e71500250175019508810295017508810195067508150025650507190029658100c0")       # the plain boot keyboard


def uinput(name, product, bits):
    """A device from /dev/uinput; stays as long as the file is open."""
    fd = os.open("/dev/uinput", os.O_RDWR)
    for request, codes in bits.items():
        for code in codes:
            fcntl.ioctl(fd, request, code)
    fcntl.ioctl(fd, 0x405C5503, struct.pack("<HHHH80sI", 3, 0x046D, product, 1, name, 0))                                  # UI_DEV_SETUP
    fcntl.ioctl(fd, 0x5501)                                                                                                 # UI_DEV_CREATE
    return fd, Path("/sys/devices/virtual/input") / fcntl.ioctl(fd, 0x8040552C, bytes(64)).rstrip(b"\0").decode()           # UI_GET_SYSNAME


def devices():
    EV, KEY, REL, ABS, LED = 0x40045564, 0x40045565, 0x40045566, 0x40045567, 0x40045569
    made = [uinput(b"Fuzz Keyboard", 0xC31C, {EV: [1, 0x11], KEY: range(1, 100), LED: [0, 1, 2]}), uinput(b"Fuzz Mouse", 0xC077, {EV: [1, 2], KEY: [0x110, 0x111], REL: [0, 1, 8]}),
            uinput(b"Fuzz Wheel", 0xC266, {EV: [1, 3], KEY: [0x120, 0x121], ABS: [0, 1]})]
    uhid = os.open("/dev/uhid", os.O_RDWR)
    os.write(uhid, struct.pack("<I", 11) + struct.pack("<128s64s64sHHIIII4096s", b"Fuzz HID", b"", b"", len(HID), 3, 0x046D, 0xC2DD, 1, 0, HID))
    time.sleep(3)
    out = [("/dev/uhid", Path("/sys/devices/virtual/misc/uhid")), ("/dev/uinput", Path("/sys/devices/virtual/misc/uinput")), ("/dev/vhci", Path("/sys/devices/virtual/misc/vhci"))]
    for _, path in made:
        out += [("the device itself", path)] + [("its lights", p) for p in path.glob("input*::capslock")]
        out += [(f"its {kind} node", p) for kind in ("event", "js", "mouse") for p in path.glob(kind + "[0-9]*")]
        out += [(f"/dev/input/{kind}*", p) for kind in ("event", "js", "mouse") for p in path.glob(kind + "[0-9]*")]
    hid = next(Path("/sys/devices/virtual/misc/uhid").glob("0003:046D:C2DD.*"))
    out += [("/dev/hidraw*", next(hid.glob("hidraw/hidraw*"))), ("/dev/input/event*", next(hid.glob("input/input*/event*")))]
    return (made, uhid), [(kind, p) for kind, p in out if p.exists()]


CONDITIONS = {
    "KERNEL": ("uhid", "uinput", "u*", "vhci", "hidraw*", "event*", "js*", "mouse*", "input*", "*::capslock", "nothing", "uhi[^x]", "event[0-9]*|hidraw[0-9]*", "?*"),
    "SUBSYSTEM": ("misc", "input", "hidraw", "leds", "input|hidraw", "usb", "?*"),
    "SUBSYSTEMS": ("misc", "input", "hid", "usb", "leds"),
    "KERNELS": ("input*", "0003:046D:*", "*:046D:C2DD.*", "0003:*", "uhid", "event*"),
    "DRIVERS": ("hid-generic", "usbhid", "?*", ""),
    "ACTION": ("add", "change", "remove", "add|change"),
    "TAG": ("uaccess", "seat", "uaccess|xaccess-*"),
    "TEST": ("uevent", "nothing", "/sys/class/misc", "device/name"),
    "PROGRAM": ("/usr/bin/true", "/usr/bin/false", "/usr/bin/echo x"),
    "RESULT": ("x", "?*", ""),
    "CONST{virt}": ("kvm", "none"), "CONST{arch}": ("x86-64", "arm64"), "SYSCTL{kernel.ostype}": ("Linux", "x"),
    "DEVPATH": ("/devices/virtual/*", "*/misc/uhid", "/devices/pci*"), "SYMLINK": ("x", "?*"), "NAME": ("?*", ""),
    "ATTR{[misc/uhid]dev}": ("10:239", "x"), "ATTR{[dmi/id]sys_vendor}": ("QEMU", "x"),
    "ENV{X}": ("1", "", "?*"), "ENV{DEVTYPE}": ("usb_device", ""), "ENV{SUBSYSTEM}": ("input", "misc"),
    "ENV{DEVNAME}": ("/dev/uhid", "/dev/input/event*", "?*"), "ENV{MAJOR}": ("10", "", "?*"),
    "ENV{ID_INPUT}": ("1", ""), "ENV{ID_INPUT_KEYBOARD}": ("1", "?*"), "ENV{ID_INPUT_JOYSTICK}": ("1", "?*", ""), "ENV{NAME}": ("*Fuzz*", ""), "ENV{PRODUCT}": ("3/46d/*", ""),
    "ENV{ID_VENDOR_ID}": ("046d", ""), "ENV{ID_PATH}": ("?*", ""),
    "ATTR{dev}": ("10:239", "?*"), "ATTR{name}": ("Fuzz*", "x"), "ATTR{device/name}": ("Fuzz*", "x"), "ATTR{brightness}": ("0", "?*"), "ATTR{uevent}": ("?*",),
    "ATTR{idVendor}": ("046d",), "ATTR{capabilities/key}": ("0", "?*"),
    "ATTRS{name}": ("Fuzz*", "Fuzz Wheel", "x"), "ATTRS{id/vendor}": ("046d", "1234"), "ATTRS{phys}": ("", "?*"), "ATTRS{idVendor}": ("046d", "?*"),
    "ATTRS{inhibited}": ("0", "1"), "ATTRS{bInterfaceNumber}": ("00", "?*"), "ATTRS{power/control}": ("auto", "on"), "ATTRS{uniq}": ("", "x"), "ATTRS{properties}": ("0", "?*"),
}
IMPORTS = ('IMPORT{builtin}="input_id"', 'IMPORT{builtin}="path_id"', 'IMPORT{builtin}="hwdb"', 'IMPORT{builtin}="usb_id"', 'IMPORT{program}="/usr/bin/echo X=1"',
           'IMPORT{program}="/usr/bin/false"', 'IMPORT{cmdline}="root"', 'IMPORT{cmdline}="nothing"', 'IMPORT{parent}="ID_INPUT"', 'IMPORT{parent}="X"', 'IMPORT{db}="X"')
ACTS = ('MODE="0666"', 'MODE:="0666"', 'MODE="0664"', 'MODE="0660"', 'MODE="0600"', 'TAG+="uaccess"', 'TAG+="xaccess-x"', 'TAG+="seat"', 'TAG-="uaccess"', 'RUN+="/usr/bin/true x"',
        'RUN{program}+="/usr/bin/true y"', 'RUN{builtin}+="uaccess"', 'ENV{X}="1"', 'ENV{X}=""', 'ENV{ID_INPUT_JOYSTICK}="1"', 'ENV{SYSTEMD_WANTS}+="x.service"',
        'OPTIONS+="link_priority=1"', 'GROUP="input"')


# The places of a random file's second part. The last two files stand there always: the empty one in /etc hides the one of the same name that gives everything away
SECOND = ("usr/lib/udev/rules.d/60-y.rules", "etc/udev/rules.d/40-z.rules", "run/udev/rules.d/60-z.rules")
HIDING, HIDDEN = "etc/udev/rules.d/55-h.rules", "usr/lib/udev/rules.d/55-h.rules"


def rule_file(rng):
    """One or two files: {path: text}."""
    lines = []
    for _ in range(rng.randint(1, 8)):
        parts = [f'LABEL="{rng.choice("abc")}"'] if rng.random() < 0.25 else []
        if not parts or rng.random() < 0.15:
            for key in rng.sample(list(CONDITIONS), rng.choice((0, 1, 1, 1, 2, 2, 3))):
                value, nocase = rng.choice(CONDITIONS[key]), "i" * (rng.random() < 0.05)
                parts.append(f'{key}{rng.choice(("==", "==", "!="))}{nocase}"{value.swapcase() if nocase else value}"')
            if rng.random() < 0.12:
                parts.append(rng.choice(IMPORTS))
            what = rng.random()
            if what < 0.4:
                parts.append(f'GOTO="{rng.choice("abc")}"')
            if what > 0.3 or not parts:
                parts += rng.sample(ACTS, rng.choice((1, 1, 2)))
        joint = ", " if rng.random() > 0.1 else rng.choice((", \\\n  ", ", \\\n# why\n  "))             # a rule on several lines, sometimes with a comment between them
        lines.append(joint.join(parts))
    cut = rng.randint(1, len(lines)) if rng.random() < 0.3 else len(lines)
    second = rng.choice(SECOND)
    return {"usr/lib/udev/rules.d/50-x.rules": "\n".join(lines[:cut]) + "\n", **{f: "\n".join(lines[cut:]) + "\n" if f == second else "" for f in SECOND}}


def udev(path, action):
    """(rights, tags, programs) that the real udev decides on."""
    r = subprocess.run(["udevadm", "test", "--json=short", "--action=" + action, str(path)], capture_output=True, text=True)
    start = r.stdout.find("{")
    if r.returncode or start < 0:
        raise RuntimeError(f"udevadm: {r.returncode} {r.stdout[-300:]} {r.stderr[-300:]}")
    return json.loads(r.stdout[start:])


def really(kind, d):
    """What is wrong with udev's decision for this device? The same questions as the check's, without "every device of the kind", which one device cannot show."""
    node, tags = d.get("node") or {}, d.get("tags") or []
    queued = [q for q in d.get("queuedCommands") or []]
    if kind in MADE:
        return any(q.get("type") == "program" for q in queued) or "SYSTEMD_WANTS" in json.dumps(d.get("properties") or {})
    mode = node.get("mode")
    tagged = any(t == "uaccess" or t.startswith("xaccess-") for t in tags) or any(q.get("type") == "builtin" and "uaccess" in q.get("command", "") for q in queued)
    return mode is not None and int(str(mode), 8) & 0o006 != 0 or tagged and kind in uc.PRIVATE


def reported(root):
    rules, hwdb, out = uc.rules(root), uc.hwdb_names(root), set()
    for kind, dev in KINDS.items():
        for _, _, _, tokens, every in uc.for_device(rules, dev, hwdb):
            if uc.runs_as_root(tokens) if kind in MADE else uc.gives_away(dev, tokens, every):
                out.add(kind)
    return out


def worker(args):
    seed, cases, found = args
    os.unshare(os.CLONE_NEWNS)
    subprocess.run(["mount", "--make-rprivate", "/"], check=True)
    base = Path(tempfile.mkdtemp(dir="/run"))
    for d in ("usr/lib/udev/rules.d", "etc/udev/rules.d", "run/udev/rules.d"):
        (base / d).mkdir(parents=True)
        Path("/", d).mkdir(parents=True, exist_ok=True)
        subprocess.run(["mount", "--bind", str(base / d), "/" + d], check=True)
    (base / "usr/lib/udev/hwdb.d").symlink_to("/usr/lib/udev/hwdb.d")
    (base / HIDING).write_text("")
    (base / HIDDEN).write_text('MODE="0666", RUN+="/usr/bin/true hidden"\n')
    rng, count, missed = random.Random(seed), Counter(), []
    for _ in range(cases):
        parts, action = rule_file(rng), rng.choice(("add", "change"))
        for f, text in parts.items():
            (base / f).write_text(text)
        said = reported(base)
        for kind, path in found:
            bad = really(kind, udev(path, action))
            count["udev does it" if bad else "udev does not", "reported" if kind in said else "MISSED" if bad else "not reported"] += 1
            if bad and kind not in said:
                missed.append((kind, action, "".join((f"# /{f}\n" if f in SECOND else "") + text for f, text in parts.items() if text.strip())))
    return count, missed


if __name__ == "__main__":
    cases, seed, jobs = int(sys.argv[2]), int(sys.argv[3]) if len(sys.argv) > 3 else 1, os.cpu_count()
    subprocess.run(["modprobe", "-a", "uhid", "hci_vhci"])
    subprocess.run(["udevadm", "settle"])
    keep, found = devices()
    virt, version = (subprocess.run(c, capture_output=True, text=True).stdout.strip() for c in (["systemd-detect-virt"], ["udevadm", "--version"]))
    print(f"# {virt}, udev {version}, {cases} random sets of rules (seed {seed}), each for {len(found)} devices:",
          ", ".join(f"{n} x {k}" if n > 1 else k for k, n in Counter(k for k, _ in found).items()))
    with multiprocessing.Pool(jobs) as pool:
        results = pool.map(worker, [(f"{seed}-{j}", cases // jobs + (j < cases % jobs), found) for j in range(jobs)], chunksize=1)
    total, missed = sum((c for c, _ in results), Counter()), [m for _, ms in results for m in ms]
    for key, n in sorted(total.items()):
        print(f"  {key[0]:<14} {key[1]:<13} {n}")
    for kind, action, text in sorted(missed, key=lambda m: len(m[2]))[:8]:
        print(f"MISSED for {kind} ({action}):\n  " + text.strip().replace("\n", "\n  "))
    print("RESULT:", "FAIL" if missed or not total[("udev does it", "reported")] else "PASS")
    sys.exit(bool(missed))
