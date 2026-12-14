#!/usr/bin/python3
"""Stop the build if a udev rule of the base gives input devices away, or runs a program as root for a device that any program can make up.

A program that may open /dev/uhid or /dev/uinput can type, aim and click as if a keyboard or a mouse did it, under any name. One that may read other devices can log what is typed.
The base of 0.1.8 brought a rule that gave /dev/uhid to every user, for one racing wheel (TGOS replaces that file, 71-logi-ffb-uhid.rules). So a person has to read

  * a rule (or a line in tmpfiles.d) that lets everybody read or write a device that makes input or hands it out, or that runs chmod or setfacl for such a device;
  * a rule that gives such a device to the person at the screen ("uaccess") or to any session that asks for it ("xaccess-..."), and so to every program there, if it makes whole HID
    devices (PRIVATE), or if the rule is about every device of a kind on which typing can be read (TYPING), not only certain products. /dev/uinput may belong to the person at the
    screen: Steam Input needs it, as in every Bazzite;
  * a rule that runs a program as root, or starts a unit, for an input device that a program can make with /dev/uinput. Such a program chooses the device's name and numbers.
    (Rules about HID devices, such as the one that changes a Logitech wheel's driver, are not looked at: no program can make those up as long as /dev/uhid belongs to root.)
  * a rule with a part that this check cannot read.

What was read and is all right stands in KNOWN with the reason, by the rule's whole text: a rule that changes has to be read again.

The rules are not run but judged for every kind of device with yes, no or maybe, and maybe counts as yes: rather too much is found than too little. "No" is only said of what such a
device can never have. One from /dev/uinput has no USB parent, for example, so a rule that asks for a USB vendor is not about it.
"""
import argparse
import re
import sys
from fnmatch import fnmatchcase
from pathlib import Path

# A file hides one of the same name in a later folder
RULES = ("etc/udev/rules.d", "run/udev/rules.d", "usr/local/lib/udev/rules.d", "usr/lib/udev/rules.d")
TMPFILES = ("etc/tmpfiles.d", "run/tmpfiles.d", "usr/local/lib/tmpfiles.d", "usr/lib/tmpfiles.d")
HWDB = ("etc/udev/hwdb.d", "usr/lib/udev/hwdb.d")
TOKEN = re.compile(r'([A-Z_]+)\s*(?:\{([^}]*)\})?\s*(==|!=|\+=|-=|:=|=)\s*([ei]?)"((?:[^"\\]|\\.)*)"')
YES, MAYBE, NO = 2, 1, 0
ASKS = ("==", "!=")
NUMBERS = [*range(100), 100, 137, 255, 1023]


class Device:
    """A kind of device: its names, its nodes under /dev, its subsystem, its parents' names, and the attributes and properties that the kernel gives it. parents=None stands for
    real hardware, which may have any parent, attribute and property."""
    def __init__(self, what, names, subsystem, folder=None, parents=None, attrs=(), env=()):
        self.what, self.names, self.subsystem, self.parents, self.attrs, self.env = what, names, subsystem, parents, {"dev", "uevent", *attrs}, set(env)
        self.nodes = [f"/dev/{folder}{n}" for n in names] if folder is not None else []


def numbered(name):
    return [f"{name}{n}" for n in NUMBERS]


PRIVATE = ("/dev/uhid", "/dev/vhci")                          # they make whole HID devices, or the Bluetooth adapter to which such a device would be connected
TYPING = ("/dev/hidraw*", "/dev/usb/hiddev*", "/dev/usbmon*", "/dev/input/event*")
# The attributes that name a product or its maker, and the properties that every keyboard has. A rule that asks for nothing but other attributes and these properties is about every
# device of a kind.
PRODUCT = ("idVendor", "idProduct", "bcdDevice", "manufacturer", "product", "serial", "interface", "name", "phys", "uniq", "modalias", "id/vendor", "id/product", "id/version")
COMMON = ("ACTION", "DEV*", "DRIVER", "SUBSYSTEM", "MAJOR", "MINOR", "TAGS", "*SEAT", "ID_BUS", "ID_TYPE", "ID_PATH*", "ID_INPUT", "ID_INPUT_KEY*", "ID_INTEGRATION",
          "ID_USB_DRIVER", "ID_USB_INTERFACE*", "ID_USB_TYPE")
NODES = [Device("/dev/uhid", ["uhid"], "misc", "", []), Device("/dev/vhci", ["vhci"], "misc", "", []), Device("/dev/uinput", ["uinput"], "misc", "", []),
         Device("/dev/hidraw*", numbered("hidraw"), "hidraw", ""), Device("/dev/usb/hiddev*", numbered("hiddev"), "usbmisc", "usb/"),
         Device("/dev/usbmon*", numbered("usbmon"), "usbmon", ""), Device("/dev/input/event*", numbered("event"), "input", "input/"),
         Device("/dev/input/js*", numbered("js"), "input", "input/"), Device("/dev/input/mouse*", [*numbered("mouse"), "mice"], "input", "input/")]

# What a program can make with /dev/uinput: an input device, its nodes and its lights. The attributes and properties are those of drivers/input/input.c and drivers/leds/led-class.c
INPUT = [f"id/{a}" for a in ("bustype", "vendor", "product", "version")] + [f"capabilities/{a}" for a in ("ev", "key", "rel", "abs", "msc", "led", "snd", "ff", "sw")] + \
        ["name", "phys", "uniq", "modalias", "properties", "inhibited"]
UEVENT = ("PRODUCT", "NAME", "PHYS", "UNIQ", "PROP", "EV", "KEY", "REL", "ABS", "MSC", "LED", "SND", "FF", "SW", "MODALIAS")
LIGHTS = ("numlock", "capslock", "scrolllock", "compose", "kana", "sleep", "suspend", "mute", "misc", "mail", "charging")
MADE = [Device("the device itself", numbered("input"), "input", None, [], INPUT, UEVENT),
        *(Device(f"its {n} node", numbered(n), "input", "input/", numbered("input"), INPUT) for n in ("event", "js", "mouse")),
        Device("its lights", [f"{i}::{n}" for i in numbered("input") for n in LIGHTS], "leds", None, numbered("input"), [*INPUT, "brightness", "max_brightness", "trigger"])]
ANY_ENV = ("ACTION", "DEVPATH", "SEQNUM", "TAGS", "CURRENT_TAGS", "USEC_INITIALIZED", "DEVLINKS", "MAJOR", "MINOR")
BUILTIN = {"input_id": ["ID_INPUT*"], "path_id": ["ID_PATH*"], "keyboard": [], "uaccess": [], "kmod": [],                           # the properties that udev's own helpers set
           "usb_id": ["ID_VENDOR*", "ID_MODEL*", "ID_REVISION", "ID_SERIAL*", "ID_TYPE", "ID_INSTANCE", "ID_BUS", "ID_USB_*"]}


def files(root: Path, folders, suffix: str) -> list[Path]:
    """The files that count, in the order in which they are read. A link to /dev/null hides the file of the same name in a later folder."""
    seen = {}
    for d in folders:
        for f in sorted((root / d).glob("*" + suffix)):
            seen.setdefault(f.name, f)
    return [seen[n] for n in sorted(seen) if seen[n].is_file()]


def rules(root: Path):
    """[(file, line number, text, [(key, attribute, operator, ignore case, value)])], continued lines joined as udev does it: a comment inside such a rule is skipped."""
    out = []
    for f in files(root, RULES, ".rules"):
        start, whole = 0, ""
        for n, line in enumerate(f.read_text(errors="replace").splitlines() + [""], 1):
            line = line.strip()
            if line.startswith("#"):
                continue
            start, more = start or n, line.endswith("\\")
            whole += line[:-1] + " " if more else line
            if not more:
                if whole.strip():
                    out.append((f, start, re.sub(r"\s+", " ", whole).strip(), [(k, a, op, "i" in e, v) for k, a, op, e, v in TOKEN.findall(whole)]))
                start, whole = 0, ""
    return out


def hwdb_names(root: Path) -> set[str]:
    """The properties that the hardware database can give to a device."""
    names = set()
    for f in files(root, HWDB, ".hwdb"):
        names.update(re.findall(r"^ ([^\s#=]+)=", f.read_text(errors="replace"), re.M))
    return names or {"*"}


def answer(values, op: str, nocase: bool, pattern: str) -> int:
    """Does "a|b*" fit? All values: yes, some: maybe, none: no. The other way round for !=."""
    if nocase:
        values, pattern = [v.lower() for v in values], pattern.lower()
    hits = sum(any(fnmatchcase(v, p) for p in pattern.replace("[^", "[!").split("|")) for v in values)
    got = YES if hits == len(values) else MAYBE if hits else NO
    return got if op == "==" else YES - got


def asks(token, dev: Device, env: set[str]) -> int:
    """Does this part of a rule hold for such a device? env: the properties that it can have by now; a name with * stands for many."""
    key, attr, op, nocase, value = token
    if key == "KERNEL":
        return answer(dev.names, op, nocase, value)
    if key == "SUBSYSTEM":
        return answer([dev.subsystem], op, nocase, value)
    if key == "ENV" and attr == "DEVTYPE" and attr not in env:                                                # none of these kinds of devices has one
        return answer([""], op, nocase, value)
    if dev.parents is None:
        return MAYBE
    if key == "KERNELS":                                                                                      # the keys with an S at the end also ask the parents
        return answer(dev.names + dev.parents, op, nocase, value)
    if key == "SUBSYSTEMS":
        return answer([dev.subsystem] + ["input"] * bool(dev.parents), op, nocase, value)
    if key in ("DRIVER", "DRIVERS"):
        return answer([""], op, nocase, value)
    if key in ("ATTR", "ATTRS"):                                                                              # an attribute that is missing fits neither == nor !=
        plain = re.sub(r"^(\./|device/)+", "", attr)
        return MAYBE if plain in dev.attrs or re.match(r"\[|power/|.*\.\.", plain) else NO                    # ("[dmi/id]board_name" asks another device)
    if key == "ENV" and attr in ("DEVNAME", "SUBSYSTEM"):
        return answer((dev.nodes or [""]) if attr == "DEVNAME" else [dev.subsystem], op, nocase, value)
    if key == "ENV" and attr not in env and not any("*" in e and fnmatchcase(attr, e) for e in env):
        return answer([""], op, nocase, value)                                                                # nothing sets it, so it is empty
    return MAYBE


def picks(token) -> int:
    """1: only certain devices fit this condition, by their maker, their product or a kind that nobody types on. -1: all but such devices fit. 0: it is about something else."""
    key, attr, op, _, value = token
    if key in ("ATTR", "ATTRS"):
        certain = value.strip("?*") and re.sub(r"^(\./|device/)+", "", attr) in PRODUCT
    elif key == "ENV":
        certain = not any(fnmatchcase(attr, c) for c in COMMON)
    else:
        certain = key == "KERNELS" and re.search(r"[:*][0-9A-Fa-f]{4}", value)                                # the maker's number, as in "0003:046D:C2DD.*" and "*28DE:*"
    return 0 if not certain else 1 if (op == "==") == bool(value) else -1


def for_device(all_rules, dev: Device, hwdb: set[str]):
    """The rules that can apply to such a device, and whether each is about every one of its kind. A GOTO is followed on all ways that a device can take, so no rule is left out."""
    env, file = {*ANY_ENV, *dev.env}, None
    labels = {(f, value): i for i, (f, _, _, tokens) in enumerate(all_rules) for key, _, _, _, value in tokens if key == "LABEL"}
    for i, (f, n, text, tokens) in enumerate(all_rules):
        if f != file:
            file, here, ways = f, True, {}                                       # here: who gets to this rule? True: every such device, False: certain ones, None: nobody
        for key, _, _, _, value in tokens:                                       # ways: the same for those who jump to a label ahead
            if key == "LABEL" and value in ways:
                here = bool(here) or ways.pop(value)
        asked = [(t, MAYBE if t[0] in ("PROGRAM", "IMPORT") else asks(t, dev, env)) for t in tokens if t[2] in ASKS or t[0] in ("PROGRAM", "IMPORT")]
        applies = here is not None and all(a != NO for _, a in asked)
        static = any(k == "OPTIONS" and f"/dev/{v.removeprefix('static_node=')}" in dev.nodes for k, _, _, _, v in tokens)
        if not applies and not static:                                           # (a static node gets its rights at every start, whatever is asked and whoever gets here)
            continue
        picked = [picks(t) for t, a in asked if a == MAYBE]
        every = bool(here) and 1 not in picked
        yield f, n, text, tokens, every
        for key, attr, op, _, value in tokens if applies else []:
            if key == "ENV" and op not in ASKS:
                env.add(attr)
            elif key == "IMPORT" and attr == "builtin":
                name = value.split()[0]
                env.update(hwdb if name == "hwdb" else BUILTIN.get(name, ["*"]))
            elif key == "IMPORT" and attr in ("db", "parent", "cmdline"):
                env.add(value)
            elif key == "IMPORT" and attr == "file":                             # (what a program prints is for the person who reads the rule)
                env.add("*")
            elif key == "GOTO" and labels.get((f, value), -1) > i:               # udev ignores a GOTO without a label ahead
                ways[value] = ways.get(value, False) or every
                here = here and any(p >= 0 for p in picked) if picked else None


def gives_away(dev: Device, tokens, every: bool) -> bool:
    late = any(key == "TAG" and op == "==" and "uaccess" in value for key, _, op, _, value in tokens)          # systemd's own last step for the devices that have the tag
    for key, attr, op, _, value in tokens:
        if key in ("RUN", "PROGRAM", "IMPORT") and re.search(r"\b(chmod|setfacl)\b", value):
            return True
        if op in (*ASKS, "-="):
            continue
        if key == "MODE" and (not re.fullmatch(r"[0-7]+", value) or int(value, 8) & 0o006):
            return True
        handed_out = re.fullmatch(r"uaccess|xaccess-.*", value) and (key == "TAG" or key == "RUN" and attr == "builtin" and not late)
        if handed_out and (dev.what in PRIVATE or every and dev.what in TYPING):
            return True
    return False


def runs_as_root(tokens) -> bool:
    return any(key in ("RUN", "PROGRAM", "IMPORT") and attr in ("", "program") or key == "ENV" and attr == "SYSTEMD_WANTS" and op not in ASKS
               for key, attr, op, _, value in tokens if value)


def found(root: Path) -> list[tuple[Path, int, str, str]]:
    """(file, line, text, what is wrong) for every rule that gives input away or runs a program for a made-up device."""
    all_rules, hwdb, out = rules(root), hwdb_names(root), {}
    for f, n, text, _ in all_rules:
        if re.sub(r"[\s,]", "", TOKEN.sub("", text)):
            out[f, n, text] = ("has a part that this check cannot read", [])
    for dev in NODES:
        for f, n, text, tokens, every in for_device(all_rules, dev, hwdb):
            if gives_away(dev, tokens, every):
                out.setdefault((f, n, text), ("gives away", []))[1].append(dev.what)
    for f in files(root, TMPFILES, ".conf"):
        for n, line in enumerate(f.read_text(errors="replace").splitlines(), 1):
            part = line.split()
            for dev in NODES if len(part) > 2 and part[1].startswith("/dev/") else []:
                opened = part[0][0] in "aA" or re.fullmatch(r"[:~]*[0-7]+", part[2]) and int(part[2].lstrip(":~"), 8) & 0o006                     # an ACL, or rights for everybody
                if opened and any(fnmatchcase(node, part[1]) for node in dev.nodes):
                    out.setdefault((f, n, " ".join(part)), ("gives away", []))[1].append(dev.what)
    for dev in MADE:
        for f, n, text, tokens, _ in for_device(all_rules, dev, hwdb):
            if runs_as_root(tokens):
                out.setdefault((f, n, text), ("runs a program as root for what any program can make up with /dev/uinput:", []))[1].append(dev.what)
    return [(f, n, text, f"{what} {', '.join(devices)}".strip()) for (f, n, text), (what, devices) in out.items()]


# (file, the rule's whole text): why it is all right. All of them were in the base of 0.1.7 too, except the one of logitech-trueforce
WHEEL = "only a real racing wheel with this maker's USB number: its axes and buttons can be read and turned by other users' programs too"
SETTINGS = " ".join("/sys/class/hidraw/%k/device/" + name for name in (
    "wheel_*", "range", "range_restore", "gain", "autocenter", "combine_pedals", "damper_level", "spring_level", "friction_level"))
KNOWN = {
    ("50-udev-default.rules", 'SUBSYSTEM=="input", KERNEL=="js[0-9]*", MODE="0664"'): "systemd's own: everybody may read the old joystick nodes; keyboards and mice have none",
    ("99-fanatec-wheel-perms.rules", 'SUBSYSTEMS=="usb", ATTRS{idVendor}=="0eb7", MODE="0666"'): WHEEL,
    **{("99-hori-wheel.rules", f'SUBSYSTEM=="{s}", ATTRS{{idVendor}}=="0f0d", ATTRS{{idProduct}}=="{p}", MODE="0666", '
        'ENV{ID_INPUT_JOYSTICK}="1", ENV{ID_CLASS}="joystick", TAG+="uaccess"'): WHEEL for s in ("hidraw", "input") for p in ("0186", "017a")},
    **{(f, f'{start}KERNEL=="input*", ATTRS{{name}}=="Lic Pro Controller", RUN{{program}}+="/bin/sh -c \'udevadm test-builtin uaccess /sys/%p/../../hidraw/hidraw*\'"'):
       "gives the person at the screen the hidraw node beside such a controller; a made-up device has none there, and nothing that its maker chose gets into the command"
       for f, start in (("60-steam-input.rules", ""), ("71-powera-gdu.rules", 'ACTION!="remove", '))},
    ("71-seat.rules", 'SUBSYSTEM=="input", ATTR{name}=="Wiebetech LLC Wiebetech", RUN+="/usr/bin/loginctl lock-sessions"'):
        "systemd's own: locks the screen, which a program may do anyway",
    ("80-iio-sensor-proxy.rules", 'TAG+="systemd", ENV{SYSTEMD_WANTS}+="iio-sensor-proxy.service"'):
        "starts the service that reads the sensors for turning the screen; it gets no more than numbers",
    ("80-libinput-device-groups.rules", 'ATTRS{phys}=="?*", IMPORT{program}="/usr/lib/udev/libinput-device-group %S%p"'):
        "libinput's own: reads the device's entry in /sys and prints a group name",
    **{("90-libinput-fuzz-override.rules", f'ATTRS{{capabilities/abs}}!="0", ENV{{{e}}}=="1", IMPORT{{program}}="/usr/lib/udev/libinput-fuzz-extract %S%p", '
        'RUN{program}+="/usr/lib/udev/libinput-fuzz-to-zero %S%p", GOTO="libinput_fuzz_override_end"'):
       "libinput's own: sets the noise filter of this one device" for e in ("ID_INPUT_TOUCHPAD", "ID_INPUT_TOUCHSCREEN")},
    ("99-input-remapper.rules", 'ACTION=="add", SUBSYSTEM=="input", KERNEL=="event*", ENV{ID_PATH}!="platform-sound", ATTRS{phys}!="input-remapper*", '
     'RUN+="/bin/input-remapper-control --command autoload --device $env{DEVNAME}"'): "asks the input remapper for the key map that the user has saved for a device of this name",
    ("70-logitech-trueforce.rules", rf'''RUN+="/bin/sh -c 'for f in {SETTINGS}; do [ -e \"$$f\" ] || continue; chmod 0666 \"$$f\"; done'"'''):
        "only a real Logitech wheel: everybody may change its settings (range, force, pedals, lights). The one file among them that takes raw commands for the wheel, "
        "wheel_hidpp_debug, is not in the driver of the image",
}


def check(root: Path) -> list[str]:
    return [f"{f.relative_to(root)}:{n} {what}: {text}" for f, n, text, what in found(root) if (f.name, text) not in KNOWN]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="/", type=Path)
    a = ap.parse_args()
    bad = check(a.root)
    for line in bad:
        print("udev-check:", line, file=sys.stderr)
    if not bad:
        print(f"udev-check: no rule gives input away or runs a program for a made-up device, except the {len(KNOWN)} that were read")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
