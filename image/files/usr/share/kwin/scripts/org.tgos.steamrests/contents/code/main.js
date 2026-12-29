// TGOS (KI-695, D-545): Steam's window draws itself again for every picture of the game in front of it, on the same graphics card. While KWin has to draw the game's pictures too (HDR), some of
// them pass the game's next piece of work on the card and some wait behind it, and the picture hitches. A minimized Steam draws nothing. So this script minimizes Steam's windows while the window
// that has the focus covers them completely, and shows them again, at their old place, as soon as it does not. What it leaves alone:
//   - a window of Steam's that is minimized already: it stays minimized after the game
//   - Steam in full screen (Big Picture), and a Steam window of which something can be seen, for example on a second screen
//   - Steam behind TGOS's console mode when a game ends: console mode covers it as well
// Off: System Settings > Window Management > KWin Scripts.
"use strict";

const SETTLED = 1000;            // ms with the same window in front before Steam goes: a start-up picture or a quick Alt+Tab moves nothing
const away = new Set();          // Steam's windows that this script minimized

// Some games open a window without a frame that has the size of the screen, and KWin does not call that full screen, but maximized where the bar hides itself. A browser that is maximized there
// looks the same, and Steam rests behind it too.
const isBare = w => w.clientGeometry.width === w.frameGeometry.width && w.clientGeometry.height === w.frameGeometry.height;
const isOfSteam = w => String(w.resourceClass).toLowerCase() === "steam";
const isSteams = w => w.normalWindow && !w.transient && !w.fullScreen && isOfSteam(w);
const isHere = w => w.desktops.length === 0 || w.desktops.includes(workspace.currentDesktop);

/** Whether the window `f` fills a screen and lies above `w`, and nothing of `w` can be seen. */
function covers(f, w) {
    if (!f || f.deleted || f === w || f.minimized || !f.normalWindow || isOfSteam(f) || !(f.fullScreen || isBare(f)) || f.stackingOrder < w.stackingOrder || !isHere(w)) return false;
    const c = f.frameGeometry, r = w.frameGeometry;
    let seen = false, filled = false;
    for (const s of workspace.screens) {
        const g = s.geometry;
        const left = Math.max(g.x, r.x), top = Math.max(g.y, r.y), right = Math.min(g.x + g.width, r.x + r.width), bottom = Math.min(g.y + g.height, r.y + r.height);
        if (left < right && top < bottom && !(c.x <= left && c.y <= top && c.x + c.width >= right && c.y + c.height >= bottom)) seen = true;
        if (c.x <= g.x && c.y <= g.y && c.x + c.width >= g.x + g.width && c.y + c.height >= g.y + g.height) filled = true;
    }
    return filled && !seen;
}

function put(w, down) {
    down ? away.add(w) : away.delete(w);         // first: the window's signal comes during the next line
    if (w.minimized !== down) w.minimized = down;
}

/** Shows what `f`, the window in front, does not cover. The focus stays where it is. */
function bringBack(f) {
    for (const w of [...away]) if (!covers(f, w)) put(w, false);
}

function sendAway() {
    const f = workspace.activeWindow, all = workspace.windowList();
    for (const w of all) {
        // KWin minimizes a window's dialogs with it, so all of them have to be covered as well
        if (isSteams(w) && !w.minimized && covers(f, w) && all.every(d => d.transientFor !== w || d.minimized || covers(f, d))) put(w, true);
    }
}

const soon = new QTimer(), settled = new QTimer();
soon.interval = 50;
settled.interval = SETTLED;
soon.singleShot = settled.singleShot = true;
soon.timeout.connect(() => bringBack(workspace.activeWindow));
settled.timeout.connect(sendAway);

function look() {
    if (away.size && !soon.active) soon.start();
    settled.start();
}

function follow(w) {
    if (!w.normalWindow) return;
    w.fullScreenChanged.connect(look);
    w.frameGeometryChanged.connect(() => { if (w === workspace.activeWindow || isOfSteam(w)) look(); });
    w.minimizedChanged.connect(() => {
        if (!w.minimized) away.delete(w);        // somebody brought it back by hand
        look();
    });
    // KWin says that a window closes, and then looks for the one that gets the focus. A minimized one gets none, so Steam is back before that, and KWin chooses as it always does.
    // Under the game can be another window that covers Steam: console mode.
    w.closed.connect(() => {
        if (away.size && w === workspace.activeWindow) bringBack([...workspace.stackingOrder].reverse().find(u => u !== w && u.normalWindow && !u.deleted && !u.minimized && isHere(u)));
    });
    look();
}

workspace.windowAdded.connect(follow);
workspace.windowRemoved.connect(w => {
    away.delete(w);
    look();
});
workspace.windowActivated.connect(look);
workspace.screensChanged.connect(look);
workspace.currentDesktopChanged.connect(look);
workspace.windowList().forEach(follow);
