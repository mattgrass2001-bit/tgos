#!/usr/bin/python3
"""Stop the build if the system bus lets anybody but root and the group wheel call input-remapper's service, or anybody but root own its name (KI-108, D-076).

input-remapper's service runs as root, takes input devices away from the desktop and types in their place what it is told; it does not ask who calls it. Its own policy file let
every user call and own it. TGOS replaces that file (image/files/usr/share/dbus-1/system.d/inputremapper.Control.conf). This check reads the bus's configuration as the bus does:
system.conf with its <include> and <includedir> entries, the files of a folder in the order of their names, and the rules of the contexts default, group, user, at_console and
mandatory in that order, the last rule that fits a message deciding. It then asks, for every method of the service, whether a caller may send it and own the name:
  * root must be allowed both, and a member of wheel must be allowed to call (otherwise input-remapper stops working for the person at the screen);
  * nobody else may do either: a user in no group but their own, every user and group that a policy names, and anybody at the console.
An attribute of a rule that this check does not know counts as fitting, so it errs towards finding too much. A <policy> that it cannot place stops the build.
"""
import argparse
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

NAME = INTERFACE = "inputremapper.Control"
PATH = "/inputremapper/Control"
METHODS = ("stop_injecting", "get_state", "start_injecting", "stop_all", "set_config_dir", "autoload", "autoload_single", "hello", "quit")      # input-remapper 2.2.1, daemon.py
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


# How each attribute of a send rule answers for a method call to the service (no reply, no broadcast, no file descriptors). An attribute that is not here counts as fitting.
SEND = {"send_destination": lambda v, m: v in ("*", NAME), "send_destination_prefix": lambda v, m: NAME == v or NAME.startswith(v + "."),
        "send_interface": lambda v, m: v in ("*", INTERFACE), "send_member": lambda v, m: v in ("*", m), "send_path": lambda v, m: v == PATH,
        "send_path_namespace": lambda v, m: v == "/" or PATH == v or PATH.startswith(v.rstrip("/") + "/"), "send_type": lambda v, m: v in ("*", "method_call"),
        "send_requested_reply": lambda v, m: v != "true", "send_broadcast": lambda v, m: v != "true", "send_error": lambda v, m: False,
        "min_fds": lambda v, m: v.strip() in ("", "0")}


def fits_send(rule: ET.Element, member: str) -> bool:
    """Does an <allow> or <deny> rule fit a call of this method? Only rules with a send_ attribute are about sending."""
    a = rule.attrib
    return any(k.startswith("send_") for k in a) and all(SEND[k](v, member) for k, v in a.items() if k in SEND)


def fits_own(rule: ET.Element) -> bool:
    a = rule.attrib
    if "own" in a:
        return a["own"] in ("*", NAME)
    if "own_prefix" in a:
        return NAME == a["own_prefix"] or NAME.startswith(a["own_prefix"] + ".")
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


def check(root: Path) -> list[str]:
    try:
        pols = policies(root)
        root_caller, wheel_caller = Caller("root", ROOT, ROOT), Caller("a member of wheel", ["tgos-check-admin", "60002"], [*WHEEL, "tgos-check-admin"])
        bad = []
        if not decide(ordered(pols, root_caller), fits_own):
            bad.append(f"root may not own {NAME}: input-remapper's service could not start")
        for member in METHODS:
            for caller, want in ((root_caller, True), (wheel_caller, True)):
                if decide(ordered(pols, caller), lambda r: fits_send(r, member)) != want:
                    bad.append(f"{caller.what} may not call {member}: input-remapper would stop working")
        for caller in callers(pols):
            rules = ordered(pols, caller)
            if decide(rules, fits_own):
                bad.append(f"{caller.what} may own {NAME}")
            calls = [m for m in METHODS if decide(rules, lambda r: fits_send(r, m))]
            if calls:
                bad.append(f"{caller.what} may call {', '.join(calls)}")
        return bad
    except Unreadable as e:
        return [f"cannot read the bus's configuration: {e}"]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="/", type=Path)
    bad = check(ap.parse_args().root)
    for line in bad:
        print("dbus-check:", line, file=sys.stderr)
    if not bad:
        print(f"dbus-check: only root owns {NAME}, and only root and wheel may call it")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
