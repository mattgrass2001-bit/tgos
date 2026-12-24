#!/usr/bin/python3
"""What a screen reader finds in the console mode's window, one line each: role|name|here|on. LAB ONLY; the case of lab/edge-cases.py runs it in the VM. `here` is where the controller is."""
import sys

import gi

gi.require_version("Atspi", "2.0")
from gi.repository import Atspi as A  # noqa: E402


def below(x, depth=0):
    yield x
    for i in range(min(x.get_child_count(), 400) if depth < 40 else 0):
        try:
            child = x.get_child_at_index(i)
        except Exception:  # noqa: BLE001 - it went away meanwhile
            continue
        if child:
            yield from below(child, depth + 1)


desktop = A.get_desktop(0)
for i in range(desktop.get_child_count()):
    program = desktop.get_child_at_index(i)
    if program and (sys.argv[1] if len(sys.argv) > 1 else "tgos.Console") in (program.get_name() or ""):
        for x in below(program):
            has = x.get_state_set().contains
            if has(A.StateType.SHOWING) and x.get_name():
                print(x.get_role_name(), " ".join(x.get_name().split()), "here" if has(A.StateType.FOCUSED) else "", "on" if has(A.StateType.CHECKED) else "", sep="|")
