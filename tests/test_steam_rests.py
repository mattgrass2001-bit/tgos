"""KWin script org.tgos.steamrests (KI-695, D-545): Steam's windows are minimized while a full-screen game covers them. The same steps in a real KWin: evidence/fixes/game-stutter/try-steam-rests.py."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "image/files/usr/share/kwin/scripts/org.tgos.steamrests"

# As much of KWin as the script asks for: windows whose signals come at once, the focus that goes to the window that had it before when one closes, and a clock that the test moves
WORLD = """
const signal = () => { const f = []; const s = (...a) => f.slice().forEach(x => x(...a)); s.connect = x => f.push(x); return s; };
let clock = 0, timers = [];
class QTimer {
    constructor() { this.timeout = signal(); this.due = null; timers.push(this); }
    get active() { return this.due !== null; }
    start() { this.due = clock + this.interval; }
}
const wait = ms => { const end = clock + ms; for (;;) {
    const t = timers.filter(t => t.active && t.due <= end).sort((a, b) => a.due - b.due)[0];
    if (!t) break;
    clock = t.due; t.due = null; t.timeout(); }
    clock = end; };
const windows = [], chain = [], stack = [];
const watched = (w, name, value) => { const changed = w[name + 'Changed'] = signal(); Object.defineProperty(w, name, { get: () => value, set: v => { if (v !== value) { value = v; changed(); if (name === 'minimized' && v && w === workspace.activeWindow) next(w); } } }); };
const raise = w => { if (stack.includes(w)) stack.splice(stack.indexOf(w), 1); stack.push(w); };
const workspace = { screens: SCREENS, windowList: () => windows.slice(), focus: null, currentDesktop: 'one', get stackingOrder() { return stack.slice(); },
    get activeWindow() { return this.focus; },
    set activeWindow(w) { if (w && w.minimized) w.minimized = false; this.focus = w; if (w) { if (chain.includes(w)) chain.splice(chain.indexOf(w), 1); chain.push(w); raise(w); } this.windowActivated(w); } };
for (const s of ['windowAdded', 'windowRemoved', 'windowActivated', 'screensChanged', 'currentDesktopChanged']) workspace[s] = signal();
const next = w => { workspace.activeWindow = chain.filter(x => x !== w && !x.minimized && !x.deleted && x.desktops.includes(workspace.currentDesktop)).pop() || null; };
const open = (caption, resourceClass, more = {}) => {
    const w = { caption, resourceClass, normalWindow: true, transient: false, transientFor: more.transientFor || null, deleted: false, closed: signal(), desktops: ['one'], get stackingOrder() { return stack.indexOf(this); }, get clientGeometry() { const g = this.frameGeometry; return { width: g.width, height: g.height - (more.bare || this.fullScreen ? 0 : 30) }; } };
    watched(w, 'minimized', false); watched(w, 'fullScreen', more.fullScreen || false);
    watched(w, 'frameGeometry', more.at || (more.fullScreen ? workspace.screens[0].geometry : { x: 100, y: 100, width: 700, height: 400 }));
    w.transient = !!w.transientFor;
    windows.push(w); raise(w); workspace.windowAdded(w); workspace.activeWindow = w; return w; };
const close = w => { w.deleted = true; w.closed(); if (w === workspace.activeWindow) next(w); windows.splice(windows.indexOf(w), 1); stack.splice(stack.indexOf(w), 1); chain.splice(chain.indexOf(w), 1); workspace.windowRemoved(w); };
const said = [], say = () => said.push(windows.map(w => (w.minimized ? '-' : '') + w.caption + (w === workspace.activeWindow ? '*' : '')).join(' '));
"""
ONE, TWO = "[{ geometry: { x: 0, y: 0, width: 1920, height: 1080 } }]", "[{ geometry: { x: 0, y: 0, width: 1920, height: 1080 } }, { geometry: { x: 1920, y: 0, width: 1920, height: 1080 } }]"
START = "const editor = open('Editor', 'editor'), steam = open('Steam', 'steam');"
GAME = "const game = open('Game', 'steam_app_1', { fullScreen: true }); wait(1500); say();"


def run(steps: str, screens: str = ONE) -> list[str]:
    node = shutil.which("node") or pytest.skip("no node")
    code = "'use strict';" + WORLD.replace("SCREENS", screens) + f"const steps = () => {{ {steps} }};" + "{" + (SCRIPT / "contents/code/main.js").read_text() + "} steps(); console.log(JSON.stringify(said));"
    p = subprocess.run([node, "-e", code], capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout)


@pytest.mark.parametrize("steps, said", [
    (GAME + "close(game); wait(100); say();", ["Editor -Steam Game*", "Editor Steam*"]),                                                        # and the focus is Steam's again, as without the script
    ("const game = open('Game', 'game', { fullScreen: true }); wait(900); say(); close(game); wait(2000); say();", ["Editor Steam Game*", "Editor Steam*"]),       # a start-up picture moves nothing
    ("workspace.activeWindow = editor;" + GAME + "close(game); say(); wait(2000); say();", ["Editor -Steam Game*", "Editor* Steam", "Editor* Steam"]),           # somebody who went on writing keeps the focus
    ("open('Game', 'game', { bare: true, at: workspace.screens[0].geometry }); steam.minimized = false; raise(steam); wait(1500); say();", ["Editor Steam Game*"]),       # Steam that is kept above other windows
    ("steam.desktops = ['two'];" + GAME, ["Editor Steam Game*"]),
    (GAME + "workspace.currentDesktop = 'two'; workspace.currentDesktopChanged(); wait(100); say();", ["Editor -Steam Game*", "Editor Steam Game*"]),
    ("open('Ask', 'steam', { transientFor: steam });" + GAME, ["Editor -Steam Ask Game*"]),                                                     # KWin itself minimizes the dialog then
    ("open('Game', 'game', { bare: true, at: workspace.screens[0].geometry }); wait(1500); say();", ["Editor -Steam Game*"]),
    ("open('Window', 'game', { bare: true, at: { x: 0, y: 0, width: 1920, height: 1079 } }); wait(1500); say();", ["Editor Steam Window*"]),
    ("open('Window', 'game', { at: workspace.screens[0].geometry }); wait(1500); say();", ["Editor Steam Window*"]),                              # an ordinary window with its frame
    (GAME + "workspace.activeWindow = editor; wait(100); say(); workspace.activeWindow = game; wait(1500); say();", ["Editor -Steam Game*", "Editor* Steam Game", "Editor -Steam Game*"]),
    (GAME + "workspace.activeWindow = steam; wait(3000); say(); workspace.activeWindow = game; wait(1500); say();", ["Editor -Steam Game*", "Editor Steam* Game", "Editor -Steam Game*"]),
    (GAME + "game.fullScreen = false; game.frameGeometry = { x: 0, y: 0, width: 900, height: 500 }; wait(100); say();", ["Editor -Steam Game*", "Editor Steam Game*"]),
    (GAME + "game.minimized = true; wait(100); say();", ["Editor -Steam Game*", "Editor* Steam -Game"]),
    ("steam.minimized = true;" + GAME + "close(game); wait(3000); say();", ["Editor -Steam Game*", "Editor* -Steam"]),                         # somebody's own choice stays
    ("steam.fullScreen = true;" + GAME, ["Editor Steam Game*"]),                                                                                # Big Picture
    ("const c = open('Console', 'org.tgos.console', { fullScreen: true }); wait(1500); say();" + GAME + "close(game); wait(3000); say(); close(c); wait(100); say();",
     ["Editor -Steam Console*", "Editor -Steam Console Game*", "Editor -Steam Console*", "Editor Steam*"]),
    (GAME + "const chat = open('Chat', 'steam'); workspace.activeWindow = game; wait(1500); say(); close(steam); close(game); wait(100); say();", ["Editor -Steam Game*", "Editor -Steam Game* -Chat", "Editor Chat*"]),
])
def test_what_happens_to_steams_windows(steps, said):
    assert run(START + steps) == said


def test_a_window_on_the_second_screen_stays():
    beside = "steam.frameGeometry = { x: 2000, y: 100, width: 700, height: 400 };"
    partly = "steam.frameGeometry = { x: 1500, y: 100, width: 700, height: 400 };"
    assert run(START + beside + GAME, TWO) == run(START + partly + GAME, TWO) == ["Editor Steam Game*"]
    ask = "const ask = open('Ask', 'steam', { transientFor: steam }); ask.frameGeometry = { x: 2000, y: 100, width: 300, height: 200 };"
    assert run(START + ask + GAME, TWO) == ["Editor Steam Ask Game*"]
    assert run(START + GAME + beside + "wait(100); say();", TWO) == ["Editor -Steam Game*", "Editor Steam Game*"]


def test_kwin_takes_it_as_a_script_that_is_on():
    about = json.loads((SCRIPT / "metadata.json").read_text())
    assert about["KPackageStructure"] == "KWin/Script" and about["X-Plasma-API"] == "javascript"
    assert about["KPlugin"]["Id"] == SCRIPT.name and about["KPlugin"]["EnabledByDefault"] is True
