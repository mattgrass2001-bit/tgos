"""KI-490, D-430: no order of starts, picks in the boot menu, updates and packages lets a daily update take away the settings that a PC is used with. The boot model of softboot.py with the real program, and one mark
for each version in the boot menu: whether its /etc has what was changed last. UNIT."""
from collections import deque

import pytest

from softboot import PC, digest



class Lived(PC):
    """`fresh`: the versions whose /etc has the settings that the PC is used with. A version that starts by itself is used, and something is changed there. One that is picked in the boot menu is looked at."""

    def __init__(self, tmp_path, kinds, menu, pins):
        super().__init__(kinds, menu, pins=pins, notes=tmp_path)
        fu = self.fu
        self.fresh, self.package = frozenset(menu[:1]), None
        fu.waits_note = lambda: {}                                                          # the days that an update waits do not end here
        fu.comes_by_itself = lambda: False
        fu.write_json, real = lambda path, doc: None if path == fu.waits_file() else real(path, doc), fu.write_json

    def all(self):
        last = self.fu.last_file()
        return self.state(), self.fresh, last.read_text() if last.exists() else None

    def restore(self, s):
        (menu, env, listed, rolled_back, self.kept, self.damaged), self.fresh, last = s
        self.off()
        self.menu, self.env, self.listed, self.rolled_back = list(menu), dict(env), [dict(e) for e in listed], rolled_back
        self.fu.STAGED.there = self.fu.LOCKED.there = False
        if last is None:
            self.fu.last_file().unlink(missing_ok=True)
        else:
            self.fu.last_file().write_text(last)

    def used(self, choice):
        """A start, with greenboot's restarts, until somebody can use the PC. Whether that came about."""
        for _ in range(9):
            said, choice = self.start(choice), None
            if said == "healthy":
                return True
            if said == "stays":
                return False
        return False

    def waits(self):
        deps = self.fu.deployments()
        return self.fu.waits_for(deps, next(d for d in deps if d["booted"])) is not None

    def once_more(self, name):
        """The same image as another entry of the boot menu: a package more, or a second copy."""
        while name in self.menu:
            name += "'"
        return name

    def restart_with(self, load):
        etc = self.booted in self.fresh
        self.shut_down(load)
        if load is not None:
            self.fresh = self.fresh | {load} if etc else self.fresh - {load}
        self.fresh &= set(self.menu)


def lives(pc, updates, by_hand=(1, 2)):
    """Every state that can be reached, and for those without the settings the way there."""
    first = pc.all()
    came_from, queue, lost = {first: None}, deque([first]), []

    def way(s):
        steps = []
        while came_from[s]:
            s, step = came_from[s]
            steps.append(step)
        return steps[::-1]

    while queue:
        s = queue.popleft()
        for choice in (None, *(c for c in by_hand if c < len(s[0][0]))):
            pc.restore(s)
            picked = pc.menu[choice] if choice else None
            if not pc.used(choice):
                continue
            alone = pc.booted != picked
            assert alone or choice == 1 or pc.kinds[s[0][0][0]] != "ok" or pc.menu == list(s[0][0]), ("a third line goes first", way(s), pc.menu)      # GRUB starts a second line by itself too
            if alone:
                assert not pc.waits(), ("an update waits in a version that started by itself", way(s), pc.menu, pc.booted)
                pc.fresh = frozenset({pc.booted})
            session, running, waits = pc.all(), pc.booted, pc.waits()
            refused = {e["digest"] for e in pc.listed}
            loads = [None] + [pc.once_more(u) for u in updates if digest(u) != digest(running) and digest(u) not in refused and not waits] + ([running + "'"] if alone and running + "'" in pc.kinds else [])
            for load in loads:
                pc.restore(session)
                pc.booted, pc.checked = running, True
                pc.restart_with(load)
                s2 = pc.all()
                step = f"{running} {'starts' if alone else 'is picked'}; restart with {load} loaded"
                if s2 not in came_from:
                    came_from[s2] = s, step
                    if pc.fresh:
                        queue.append(s2)
                    else:
                        lost.append((way(s2), pc.menu))
    return came_from, lost


KINDS = {"ok": "ok", "never gets to its check": "dies", "fails its check": "fails", "is not loaded by GRUB": "noload"}


@pytest.mark.parametrize("pins", [(), ("O",)], ids=["two versions", "a pinned one below them"])
@pytest.mark.parametrize("update", KINDS.values(), ids=KINDS)
def test_no_daily_update_takes_the_settings_in_use(tmp_path, update, pins):
    pc = Lived(tmp_path, {"A": "ok", "A'": "ok", "O": "ok", "N": update, "N'": update, "N''": update}, ["A", "O"], pins)
    states, lost = lives(pc, ["N"])
    assert lost == [] and len(states) > 5
