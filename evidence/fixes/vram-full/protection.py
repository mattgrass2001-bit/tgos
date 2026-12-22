#!/usr/bin/python3
"""Whose pictures may be pushed off a full graphics card? The kernel's rules, applied to a tree of video-memory cgroups (E-441).

    python3 -I protection.py            the numbers read on the development PC (pc-reading-2026-12-22.txt), and the same tree with a game that fills the card
    python3 -I protection.py --check    the checks of this file against cases worked out by hand

THEORETICAL: the arithmetic is copied by hand from Linux v7.3.6-ogc4 and runs here, not in a kernel. The functions keep the kernel's names:
  mm/page_counter.c     propagate_protected_usage(), effective_protection(), page_counter_calculate_protection()
  kernel/cgroup/dmem.c  dmem_cgroup_calculate_protection(), dmem_cgroup_state_evict_valuable(), dmem_cgroup_below_low()
  drivers/gpu/drm/ttm/ttm_bo.c  ttm_bo_evict_cb() and ttm_bo_evict_alloc(): the first round spares what `dmem.low` protects, the last does not
These rules decide about a new buffer since Linux 7.3 only (README.md, section 2).
Not in it: which buffers are locked or pinned, their order in the list, their size and place on the card.
"""
import sys

FULL = 17095983104          # dmem.capacity of the RX 9070 XT (16 GB)


class Group:
    def __init__(self, name, low=0, own=0, children=()):
        self.name, self.low, self.own, self.children, self.parent, self.elow = name, low, own, list(children), None, 0
        for c in self.children:
            c.parent = self

    @property
    def usage(self):
        return self.own + sum(c.usage for c in self.children)

    @property
    def children_low_usage(self):               # propagate_protected_usage()
        return sum(min(c.usage, c.low) for c in self.children)

    def path(self):                             # from the root down to this group
        return (self.parent.path() if self.parent else []) + [self]

    def find(self, name):
        if self.name == name:
            return self
        return next((g for c in self.children if (g := c.find(name))), None)


def effective_protection(usage, parent_usage, setting, parent_effective, siblings_protected):
    protected = min(usage, setting)
    if siblings_protected > parent_effective:
        return protected * parent_effective // siblings_protected
    ep = protected
    if parent_effective > siblings_protected and parent_usage > siblings_protected and usage > protected:
        unprotected = min(usage - protected, parent_usage - siblings_protected)
        ep += (parent_effective - siblings_protected) * unprotected // (parent_usage - siblings_protected)
    return ep


def calculate_protection(root, test):           # sets elow on the way from root (not included) down to test
    way = test.path()
    for g in way[way.index(root) + 1:]:
        if not g.usage:
            continue
        g.elow = g.low if g.parent is root else effective_protection(g.usage, g.parent.usage, g.low, g.parent.elow, g.parent.children_low_usage)


def common_ancestor(a, b):
    return [x for x, y in zip(a.path(), b.path()) if x is y][-1]


def first_round_may_take(evictor, victim):
    """May the evictor take the victim's memory in the round that spares protected memory (try_low false)?"""
    limit = common_ancestor(victim, evictor)
    if limit is victim or limit.parent is None:
        return True                             # its own memory, or no common parent below the root
    calculate_protection(limit, victim)
    return victim.usage > victim.elow


def below_low(group):
    """Counts as protected when it allocates: it may then push others out at once instead of going to system memory."""
    top = group.path()[0]
    calculate_protection(top, group)
    return group.usage <= group.elow


def desktop(session_low=0, kwin_low=0, game=0):
    """The tree of the development PC at 03:50:55 UTC on 2026-12-22, by kind of program. `game`: bytes of a game with the focus, boosted as plasma-foreground-booster does."""
    apps = [Group("launcher", FULL, 233840640), Group("chat app 1", 0, 13209600), Group("browser", 0, 276770816), Group("chat app 2", 0, 456626176)]
    if game:
        apps.append(Group("game", FULL, game))
    user = Group("user@", FULL, 0, [
        Group("session.slice", session_low, 0, [Group("kwin", kwin_low, 408309760), Group("plasmashell", 0, 362876928)]),
        Group("background.slice", 0, 0, [Group("polkit agent", FULL, 49172480)]),
        Group("app.slice", FULL, 0, apps)])
    return Group("root", 0, 0, [Group("user.slice", FULL, 0, [Group("user-N.slice", FULL, 38850560, [user])]), Group("system.slice", FULL, 24576)])


GAME = 15 * 1000 ** 3 - 100 * 1000 ** 2         # with the desktop's and the apps' use this fills the card to about 98 %


def table():
    trees = [("as TGOS and Bazzite are today", {}), ("session.slice protected (dmem.low = the whole card)", {"session_low": FULL}),
             ("session.slice protected up to 1 GiB", {"session_low": 1 << 30}), ("session.slice and KWin's service protected up to 512 MiB", {"session_low": 1 << 29, "kwin_low": 1 << 29})]
    for title, kw in trees:
        root = desktop(game=GAME, **kw)
        g = root.find
        print(f"\n{title}: {root.usage / FULL:.1%} of the card used")
        for victim in ("kwin", "plasmashell", "browser", "chat app 2"):
            print(f"  the game may push out {victim + ':':14} {'yes, in the first round' if first_round_may_take(g('game'), g(victim)) else 'only in the last round'}")
        print(f"  KWin may push out the game:    {'yes, in the first round' if first_round_may_take(g('kwin'), g('game')) else 'only in the last round'}")
        print(f"  a new buffer of the game / of KWin counts as protected: {below_low(g('game'))} / {below_low(g('kwin'))}")


def check():
    assert effective_protection(100, 200, 50, 1000, 50) == 50 + 950 * 50 // 150       # the unclaimed rest is shared by unprotected use
    assert effective_protection(100, 200, 100, 80, 200) == 40                         # claims above the parent's are cut in proportion
    assert effective_protection(100, 200, 0, 0, 0) == 0                               # a parent without protection gives none
    r = desktop(game=GAME)
    assert first_round_may_take(r.find("game"), r.find("kwin")) and not first_round_may_take(r.find("kwin"), r.find("game"))
    r = desktop(session_low=FULL, game=GAME)
    assert not first_round_may_take(r.find("game"), r.find("kwin"))
    r = desktop(session_low=1 << 28, game=GAME)                                       # too small a share protects nothing in full
    assert first_round_may_take(r.find("game"), r.find("kwin"))
    print("ok")


if __name__ == "__main__":
    check() if sys.argv[1:] == ["--check"] else table()
