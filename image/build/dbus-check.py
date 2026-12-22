#!/usr/bin/python3
"""Stop the build if the system bus lets anybody but root and the group wheel call input-remapper's service or ratbagd, or anybody but root own their names (KI-84, D-076;
KI-267, D-240), or if it lets programs call a service that nobody at TGOS has read (D-240).

input-remapper's service runs as root, takes input devices away from the desktop and types in their place what it is told; ratbagd, root too, writes into a mouse what its buttons
type. Neither asks who calls it. Their own policy files let every user call them, and one of them own the name. TGOS replaces those files (inputremapper.Control.conf and
org.freedesktop.ratbag1.conf in image/files/usr/share/dbus-1/system.d). This check reads the bus's configuration as the bus does:
system.conf with its <include> and <includedir> entries, the files of a folder in the order of their names, and the rules of the contexts default, group, user, at_console and
mandatory in that order, the last rule that fits a message deciding. It then asks, for every method of the two services, whether a caller may send it and own the name:
  * root must be allowed both, and a member of wheel must be allowed to call (otherwise the service stops working for the person at the screen);
  * nobody else may do either: a user in no group but their own, every user and group that a policy names, and anybody at the console.
An attribute of a rule that this check does not know counts as fitting, so it errs towards finding too much. A <policy> that it cannot place stops the build.

Every other name that an ordinary program may ask for more than reading stands in bus-answers.txt, with who decides there. A new one stops the build until somebody has read it.
The list says that this was read, not that the service does it right.
"""
import argparse
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

NAME = "inputremapper.Control"
METHODS = ("stop_injecting", "get_state", "start_injecting", "stop_all", "set_config_dir", "autoload", "autoload_single", "hello", "quit")      # input-remapper 2.2.1, daemon.py
RATBAG = "org.freedesktop.ratbag1"
BUTTON = f"/{RATBAG.replace('.', '/')}/button/event0/p0/b0"
PROPERTIES = "org.freedesktop.DBus.Properties"
# (the program, its name on the bus, its calls as (what to call them, interface, member, path))
CLOSED = (("input-remapper", NAME, [(m, NAME, m, "/inputremapper/Control") for m in METHODS]),
          ("ratbagd", RATBAG, [("Get", PROPERTIES, "Get", BUTTON), ("Set", PROPERTIES, "Set", BUTTON), ("SetActive", f"{RATBAG}.Profile", "SetActive", BUTTON),
                               ("Commit", f"{RATBAG}.Device", "Commit", BUTTON)]))        # ratbagd 0.18
READING = ("org.freedesktop.DBus.Introspectable", "org.freedesktop.DBus.Peer", "org.freedesktop.DBus.ObjectManager")      # interfaces that change nothing
ANSWERS = Path(__file__).resolve().parent / "bus-answers.txt"
SYSTEM_CONF = "usr/share/dbus-1/system.conf"
ROOT, WHEEL = ("root", "0"), ("wheel", "10")                                   # (Fedora's group wheel has the number 10)


class Unreadable(Exception):
    pass


def policies(root: Path) -> list[tuple[dict, list[ET.Element]]]:
    """[(the <policy> element's attributes, its rules)] in the order in which the bus reads them."""
    out, seen = [], set()

    def read(path: Path, missing_ok: bool):
        real = root / str(path).lstrip("/")
        if real in seen:
            return
        seen.add(real)
        try:
            tree = ET.parse(real)
        except FileNotFoundError:
            if missing_ok:
                return
            raise Unreadable(f"{path} is missing")
        except (ET.ParseError, OSError) as e:
            raise Unreadable(f"{path}: {e}")
        for el in tree.getroot():
            if el.tag == "policy":
                out.append((dict(el.attrib), list(el)))
            elif el.tag == "include" and el.get("selinux_root_relative") == "yes":
                continue                                                    # SELinux's contexts for the bus's names (dbus_contexts), read from SELinux's folder: not looked at
            elif el.tag == "include":
                where = Path(el.text.strip()) if el.text else None
                if where is None:
                    raise Unreadable(f"{path}: an empty <include>")
                read(where if where.is_absolute() else path.parent / where, el.get("ignore_missing") == "yes")
            elif el.tag == "includedir":
                where = Path(el.text.strip()) if el.text else None
                if where is None:
                    raise Unreadable(f"{path}: an empty <includedir>")
                folder = where if where.is_absolute() else path.parent / where
                real_folder = root / str(folder).lstrip("/")
                for f in sorted(real_folder.glob("*.conf")) if real_folder.is_dir() else []:
                    read(folder / f.name, False)

    read(Path("/" + SYSTEM_CONF), False)
    return out


class Caller:
    def __init__(self, what, users, groups, console=False):
        self.what, self.users, self.groups, self.console = what, set(users), set(groups), console


def ordered(pols, caller: Caller) -> list[ET.Element]:
    """The rules that apply to this caller, in the order in which the bus weighs them (dbus-daemon's bus/policy.c; dbus-broker does the same)."""
    out = []
    for context in ("default",):
        out += [r for attrs, rules in pols if attrs.get("context") == context for r in rules]
    out += [r for attrs, rules in pols if "group" in attrs and (attrs["group"] == "*" or attrs["group"] in caller.groups) for r in rules]
    out += [r for attrs, rules in pols if "user" in attrs and (attrs["user"] == "*" or attrs["user"] in caller.users) for r in rules]
    out += [r for attrs, rules in pols if "at_console" in attrs and (attrs["at_console"] == "true") == caller.console for r in rules]
    out += [r for attrs, rules in pols if attrs.get("context") == "mandatory" for r in rules]
    unknown = [attrs for attrs, _ in pols if not ({"context", "group", "user", "at_console"} & set(attrs)) or attrs.get("context") not in (None, "default", "mandatory")]
    if unknown:
        raise Unreadable(f"a <policy> that this check cannot place: {unknown[0]}")
    return out


# How each attribute of a send rule answers for a method call M = (name, interface, member, path): no reply, no broadcast, no file descriptors. An attribute that is not here counts as
# fitting.
SEND = {"send_destination": lambda v, m: v in ("*", m[0]), "send_destination_prefix": lambda v, m: m[0] == v or m[0].startswith(v + "."),
        "send_interface": lambda v, m: v in ("*", m[1]), "send_member": lambda v, m: v in ("*", m[2]), "send_path": lambda v, m: v == m[3],
        "send_path_namespace": lambda v, m: v == "/" or m[3] == v or m[3].startswith(v.rstrip("/") + "/"), "send_type": lambda v, m: v in ("*", "method_call"),
        "send_requested_reply": lambda v, m: v != "true", "send_broadcast": lambda v, m: v != "true", "send_error": lambda v, m: False,
        "min_fds": lambda v, m: v.strip() in ("", "0")}


def fits_send(rule: ET.Element, call: tuple[str, str, str, str]) -> bool:
    """Does an <allow> or <deny> rule fit this call? Only rules with a send_ attribute are about sending."""
    a = rule.attrib
    return any(k.startswith("send_") for k in a) and all(SEND[k](v, call) for k, v in a.items() if k in SEND)


def fits_own(rule: ET.Element, name: str) -> bool:
    a = rule.attrib
    if "own" in a:
        return a["own"] in ("*", name)
    if "own_prefix" in a:
        return name == a["own_prefix"] or name.startswith(a["own_prefix"] + ".")
    return False


def decide(rules, fits) -> bool:
    allowed = False
    for r in rules:
        if r.tag in ("allow", "deny") and fits(r):
            allowed = r.tag == "allow"
    return allowed


def callers(pols) -> list[Caller]:
    """Everybody but root and wheel: a user in no group but their own, every user and group that a policy names, and anybody at the console."""
    named_users = {a["user"] for a, _ in pols if "user" in a} - set(ROOT) - {"*"}
    named_groups = {a["group"] for a, _ in pols if "group" in a} - set(ROOT) - set(WHEEL) - {"*"}
    out = [Caller("a user in no group but their own", ["tgos-check-user", "60001"], ["tgos-check-user", "60001"]),
           Caller("a user at the console", ["tgos-check-user", "60001"], ["tgos-check-user", "60001"], console=True)]
    out += [Caller(f"the user {u}", [u], [u]) for u in sorted(named_users)]
    out += [Caller(f"a member of the group {g}", ["tgos-check-user", "60001"], [g, "tgos-check-user"]) for g in sorted(named_groups)]
    return out


def closed(pols, program: str, name: str, calls) -> list[str]:
    """What is wrong with a service that only root and wheel may call."""
    bad = []
    if not decide(ordered(pols, Caller("root", ROOT, ROOT)), lambda r: fits_own(r, name)):
        bad.append(f"root may not own {name}: {program}'s service could not start")
    for caller in (Caller("root", ROOT, ROOT), Caller("a member of wheel", ["tgos-check-admin", "60002"], [*WHEEL, "tgos-check-admin"])):
        rules = ordered(pols, caller)
        bad += [f"{caller.what} may not call {said}: {program} would stop working" for said, *call in calls if not decide(rules, lambda r: fits_send(r, (name, *call)))]
    for caller in callers(pols):
        rules = ordered(pols, caller)
        if decide(rules, lambda r: fits_own(r, name)):
            bad.append(f"{caller.what} may own {name}")
        if can := [said for said, *call in calls if decide(rules, lambda r: fits_send(r, (name, *call)))]:
            bad.append(f"{caller.what} may call {', '.join(can)}" + ("" if name == NAME else f" of {name}"))
    return bad


def answers(pols) -> set[str]:
    """The names that an ordinary program may ask for more than reading, and the interfaces that it may use with every name. A member of wheel's program is one, too."""
    found = set()
    for caller in (*callers(pols)[:2], Caller("a member of wheel", ["tgos-check-admin", "60002"], [*WHEEL, "tgos-check-admin"])):
        rules = ordered(pols, caller)
        for r in rules:
            to, interface, member = r.get("send_destination") or r.get("send_destination_prefix"), r.get("send_interface"), r.get("send_member")
            if r.tag != "allow" or not (to or interface) or r.get("send_type") in ("method_return", "error", "signal") or r.get("send_requested_reply") == "true":
                continue
            if interface in READING or (interface == PROPERTIES and member in ("Get", "GetAll")):
                continue
            call = (to or "tgos.check.Any", interface or "tgos.check.Any", member or "tgosCheckAny", r.get("send_path") or r.get("send_path_namespace") or "/tgos/check/any")
            if decide(rules, lambda other: fits_send(other, call)):
                found.add(to or f"interface:{interface}")
    return found - {name for _, name, _ in CLOSED}


def read_before(path: Path = ANSWERS) -> set[str]:
    return {line.split()[0] for line in path.read_text(encoding="utf-8").splitlines() if line.strip() and not line.startswith("#")}


def check(root: Path, read: set[str] | None = None) -> list[str]:
    read = read_before() if read is None else read
    try:
        pols = policies(root)
        bad = [line for service in CLOSED if service[1] == NAME or any(r.get("own") == service[1] for _, rules in pols for r in rules) for line in closed(pols, *service)]
        return bad + [f"{name} answers programs without root, and nobody has read who decides what it does for them: read it, then add it to {ANSWERS.name} or close it"
                      for name in sorted(answers(pols) - read)]
    except Unreadable as e:
        return [f"cannot read the bus's configuration: {e}"]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="/", type=Path)
    bad = check(ap.parse_args().root)
    for line in bad:
        print("dbus-check:", line, file=sys.stderr)
    if not bad:
        print(f"dbus-check: only root owns {' and '.join(c[1] for c in CLOSED)}, only root and wheel may call them, and who decides at every other name that programs may call was read")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
