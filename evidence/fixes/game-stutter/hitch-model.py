#!/usr/bin/python3
"""Why a game's pictures stay too long on the screen while KWin has to draw them, and which repair helps: python3 -I hitch-model.py [all]     (E-1088; about two minutes, with `all` ten)

A model of KWin 6.8.4's render loop and commit thread (renderloop.cpp, renderjournal.cpp, drm_commit_thread.cpp), of the kernel's queue for drawing on a card with one ring (two places, KWin first among those that
wait, nothing is interrupted), of a game that keeps the card busy, and of a window behind it that draws all the time. All times in ms.
The game's part is not made up: `timings.json.gz` has, for each picture of the recording with HDR on (E-1087), how long the card worked on it and when the game handed in the next
one but one. The order of things is read in the sources; how long a program takes to answer is assumed
(`react`, `paint`, and the pauses of the window behind). It says what follows from these rules, and nothing about a real card."""
import gzip
import heapq
import json
import random
import sys
from collections import Counter, deque
from pathlib import Path


class Model:
    def __init__(s, hz=240, seed=1, dur=None, hand=None, steam=True, pending=2, cap=2, timer=True, margin=1.0, driver=False, credits=2, limit=0, occl=False, seconds=150, vblank=.32, floor=2.0, react=(.12, .10), paint=(.07, .05), cost=.2):
        s.__dict__.update(locals()); s.I = 1000 / hz; s.r = random.Random(seed); s.t = 0; s.q = []; s.n = 0; s.end = seconds * 1000
        s.high, s.norm, s.ring, s.busy = deque(), deque(), deque(), False
        s.done = {}; s.shown = []; s.draws = 0; s.flips = 0
        # KWin's render loop
        s.count = 0; s.resched = None; s.timer_at = None; s.timer_id = 0; s.lastP = 0; s.nextP = 0; s.lastNB = 0; s.triple = False; s.dbl = 0
        s.res = 0; s.var = 0; s.lastadd = None; s.applied = -1; s.prep = False; s.delayed = 0; s.last_game = -1e9
        # the commit thread
        s.base = vblank + margin; s.extra = 0; s.safe = s.base; s.sm = s.base; s.commits = []; s.target = 0; s.committed = None; s.wake = 0; s.lat = []
    def at(s, t, f, *a): s.n += 1; heapq.heappush(s.q, (max(t, s.t), s.n, f, a))
    # --- the card
    def give(s, kind, dur, then, *a):
        (s.high if kind == "kwin" else s.norm).append((kind, dur, then, a)); s.fill()
    def fill(s):
        while len(s.ring) < s.credits and (s.high or s.norm):
            s.ring.append((s.high or s.norm).popleft())
            if len(s.ring) == 1: s.at(s.t + s.ring[0][1], s.finished)
    def finished(s):
        kind, dur, then, a = s.ring.popleft()
        if s.ring: s.at(s.t + s.ring[0][1], s.finished)
        s.at(s.t + .012, s.fill); then(*a)
    # --- the game: picture k + 2 is handed in some time after k was done (its processor's part), never before k + 1
    def game(s, k):
        s.give("game", s.dur[k % len(s.dur)], s.game_done, k)
    def game_done(s, k):
        s.done[k] = s.t; h = s.hand[k % len(s.hand)] if s.hand else .5
        t = s.t + max(.05, h)
        if s.limit: s.slot = max(getattr(s, "slot", 0) + 1000 / s.limit, s.t - 1000 / s.limit); t = max(t, s.slot)
        s.at(t, s.game, k + 2)
        s.at(s.t + s.react[0] + s.r.random() * s.react[1], s.apply, k)
    def apply(s, k):
        s.applied = max(s.applied, k); s.last_game = s.t; s.schedule(game=True)
    # --- the window behind: draws, Xwayland copies it, KWin hears of it
    def behind(s): s.give("steam", .31, s.behind_done)
    def behind_done(s): s.at(s.t + .5 + s.r.random() * 4, s.copy); s.at(s.t + 1 + s.r.random() * 5, s.behind)
    def copy(s): s.give("xway", .045, lambda: None); s.give("xway", .045, s.copied)
    def copied(s): s.at(s.t + .15, s.schedule)
    # --- RenderLoop
    def schedule(s, game=False):
        if s.prep: return
        if not game:
            if s.occl: return
            if s.driver and s.t - s.last_game < 100: s.delayed += 1; s.at(s.t + 33.3, s.late, s.delayed); return
        s.delayed += 1
        if s.count < s.pending: s.next(None)
        else: s.resched = s.t if s.resched is None else min(s.resched, s.t)
    def late(s, n):
        if n == s.delayed: s.schedule(game=True)
    def next(s, nb):
        nb = s.t if nb is None else nb
        if s.timer_at is not None and nb >= s.lastNB: return
        s.plan(s.nextP, nb)
    def plan(s, last, nb):
        s.resched = None; I = s.I; nb = max(nb, s.t); exp = min(s.res + 2 * s.var + s.safe + 1, s.cap * I)
        now = max(int((s.t - s.lastP) / I), 0); to = max(int((nb - s.lastP) / I), 0) + 1; ll = max(round((last - s.lastP) / I), 0) + 1
        if to > 100: exp = max(I - .001, exp)
        adv = min(int(exp / I) + 1, s.pending)
        if adv > 1: s.triple = True; s.dbl = 0
        elif s.triple:
            if s.dbl >= 10: s.triple = False
            elif exp >= I * .95: adv = 2; s.dbl = 0; exp = I
            else: s.dbl += 1; adv = 2; exp = I
        on = s.timer_at is not None
        if on and nb >= s.lastNB: tg = s.lastP + max(round((s.nextP - s.lastP) / I), 0) * I
        else: tg = s.lastP + max(now + adv, ll, to) * I
        if on and nb < s.lastNB and tg >= s.nextP: s.lastNB = nb; return
        s.nextP = tg; s.lastNB = nb; s.timer_at = max(tg - exp, s.t); s.timer_id += 1; s.at(s.timer_at + .02, s.composite, s.timer_id)
    def composite(s, n):
        if n != s.timer_id or s.timer_at is None: return
        s.timer_at = None
        s.count += 1; s.draws += 1; start = s.t; pic = s.applied
        fr = dict(target=s.nextP, pic=pic, start=start, end=None, t=start)
        s.at(start + s.paint[0] + s.r.random() * s.paint[1], s.hand_in, fr)
    def hand_in(s, fr):
        s.give("kwin", s.cost * .5, lambda: None); s.at(s.t + .05, lambda: s.give("kwin", s.cost * .5, s.drawn, fr)); s.at(s.t + .1, s.add, fr)
    def drawn(s, fr): fr["end"] = s.t
    # --- the commit thread. vblanks are at whole multiples of I
    def vb(s, t): return (int(t / s.I + 1e-9) + 1) * s.I
    def add(s, fr): s.commits.append(fr); s.target = max(s.target, s.vb(s.t)); s.look()
    def look(s): s.wake += 1; s.at(max(s.target - s.sm, s.t), s.awake, s.wake)
    def awake(s, w):
        if w != s.wake or s.committed or not s.commits: return
        ready = lambda f: f["end"] is not None and f["end"] <= s.t and s.target + .5 >= f["target"]
        while len(s.commits) > 1 and s.commits[0]["end"] is not None and ready(s.commits[1]):
            old = s.commits.pop(0); s.commits[0]["target"] = min(old["target"], s.commits[0]["target"]); s.at(s.t + .05, s.dropped)
        if not ready(s.commits[0]): s.target += s.I; s.look(); return
        f = s.committed = s.commits.pop(0); took = .05 + s.r.random() * .1; d = (s.target - s.base) - (s.t + took)
        s.extra = min(max(s.extra - (d if d < 0 else d / 10), 0), min(3, s.I / 2)); s.sm = s.base + s.extra
        v = s.vb(s.t + took + s.vblank); s.at(v + .3, s.flipped, f, v)
    def flipped(s, f, v):
        s.committed = None; s.safe = s.sm; s.flips += 1; s.shown.append((v, f["pic"]))
        if s.commits: s.target = s.vb(s.t); s.look()
        s.at(s.t + .03, s.completed, f, v)
    def completed(s, f, v):
        s.count -= 1; s.lastP = max(s.lastP, v); rt = f["end"] - f["start"] if s.timer else .15
        s.journal(max(s.floor, rt), v)
        if s.timer_at is not None and s.t > s.lastNB: s.plan(s.lastP, s.t)
        if s.resched is not None: s.next(s.resched)
    def dropped(s):
        s.count -= 1
        if s.resched is not None: s.next(s.resched)
    def journal(s, x, v):
        dt = v - s.lastadd if s.lastadd is not None else 1e4; s.lastadd = v; r = min(max(dt / 6000, .001), .1); d = max(x - s.res, 0)
        s.var = max(d * r + s.var * (1 - r), d); r = min(max(dt / 500, .01), 1); s.res = x * r + s.res * (1 - r)
    def run(s):
        s.at(1, s.game, 0); s.at(2, s.game, 1)
        if s.steam: s.at(3, s.behind)
        while s.q and s.q[0][0] < s.end: s.t, _, f, a = heapq.heappop(s.q); f(*a)
        return s
def told(m, name, skip=2000):
    new, best = [], -1
    for v, k in m.shown:
        if k > best and v > skip: new.append((v, k))
        best = max(best, k)
    secs = (m.end - skip) / 1000; gap = [round((b[0] - a[0]) / m.I) for a, b in zip(new, new[1:])]; lat = sorted(v - m.done[k] for v, k in new)
    ms = [b[0] - a[0] for a, b in zip(new, new[1:])]; pics = sum(t > skip for t in m.done.values()); mean = sum(ms) / len(ms); c = Counter(min(9, g) for g in gap)
    # a hitch: a picture that stays at least two refreshes and at least 7 ms longer than the game's own step asks for
    own = [m.done[b[1]] - m.done[a[1]] for a, b in zip(new, new[1:])]; err = sorted(abs(x - y) for x, y in zip(ms, own))
    hitch = sum(x - (m.done[a[1] + 1] - m.done[a[1]]) > 5.5 for x, a in zip(ms, new) if a[1] + 1 in m.done) / secs
    p = lambda v, q: v[min(len(v) - 1, int(q * len(v)))]
    print(f"{name:52} game {pics/secs:5.1f} KWin {m.draws*1000/m.end:5.1f} flips {m.flips*1000/m.end:5.1f} | lost {100*(pics-len(new))/pics:4.1f}% | latency {p(lat,.05):5.1f} {p(lat,.5):5.1f} {p(lat,.95):5.1f} | >=16 ms {sum(x > 16 for x in ms)/secs:5.2f}/s  late by >5.5 ms {hitch:5.2f}/s | sd {(sum((x-mean)**2 for x in ms)/len(ms))**.5:4.2f} step error {p(err,.5):4.2f} {p(err,.95):5.2f} | {' '.join(f'{n}:{100*k/len(gap):.0f}' for n, k in sorted(c.items()))}")
D = json.loads(gzip.decompress((Path(__file__).parent / "timings.json.gz").read_bytes()))
def play(name, scene="battle", **kw):
    x = D[scene]; f = kw.pop("times", 1); told(Model(dur=[v * f for v in x["dur"]], hand=[v * f for v in x["hand"]], **kw).run(), name)


WAYS = {"as it is": {}, "Steam's window hidden (org.tgos.steamrests)": dict(steam=False), "covered windows wake KWin no more": dict(occl=True), "one picture in flight": dict(pending=1),
        "the card's time not counted": dict(timer=False), "three refreshes ahead": dict(cap=3, pending=3), "the card takes one job at a time": dict(credits=1), "a limit of 80 a second": dict(limit=80)}
MORE = {"6.7 ms a picture, 240 Hz": dict(times=.75), "4.9 ms, 240 Hz": dict(times=.55), "4 ms, 240 Hz": dict(times=.45), "13.4 ms, 240 Hz": dict(times=1.5), "9 ms, 144 Hz": dict(hz=144), "14 ms, 144 Hz": dict(hz=144, times=1.6),
        "7 ms, 120 Hz": dict(hz=120, times=.8), "13.4 ms, 120 Hz": dict(hz=120, times=1.5), "13.4 ms, 60 Hz": dict(hz=60, times=1.5), "20 ms, 60 Hz": dict(hz=60, times=2.24)}
if __name__ == "__main__":
    print("recorded, in the battle: KWin 166 a second, lost 3.2%, latency 5.6 12.9 15.4, >=16 ms 10.35/s, sd 3.41, 1:8.5 2:53.5 3:27.6 4:9.4 5:1.0")
    print("recorded, in the menu:   KWin 239 a second, lost 0.2%, latency 7.7 9.6 11.6, >=16 ms 0.03/s, 1:71 2:29")
    for what, how in ({"battle, 9 ms a picture, 240 Hz": {}, "menu, 4.8 ms, 240 Hz": dict(scene="menu")} | (MORE if "all" in sys.argv else {})).items():
        print("==", what)
        for name, way in WAYS.items():
            play(name, **{"seconds": 60 if what[0] != "m" else 34, **how, **way})
