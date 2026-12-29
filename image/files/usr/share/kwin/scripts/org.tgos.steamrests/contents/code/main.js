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
const used = [];                 // every window that had the focus, the last one at the end, as KWin keeps them for "which one is next"
let front = null;                // the window that has the focus
let ended = null;                // {next}: the window in front went away by itself, and KWin gave the focus to `next`

// Some games open a window without a frame that has the size of the screen, and KWin does not call that full screen, but maximized where the bar hides itself. A browser that is maximized there
// looks the same, and Steam rests behind it too.
const isBare = w => w.clientGeometry.width === w.frameGeometry.width && w.clientGeometry.height === w.frameGeometry.height;
const isSteams = w => w.normalWindow && !w.transient && !w.fullScreen && String(w.resourceClass).toLowerCase() === "steam";

/** Whether the window in front fills a screen and nothing of `w` can be seen. */
function covers(f, w) {
    if (!f || f.deleted || f === w || f.minimized || !f.normalWindow || isSteams(f) || !(f.fullScreen || isBare(f))) return false;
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

function bringBack() {
    const back = [...away].filter(w => !covers(workspace.activeWindow, w));
    for (const w of back) put(w, false);
    // When the game ends, KWin gives the focus to the window that had it before. A minimized one gets none, so what KWin would have done is done here.
    if (ended && ended.next === workspace.activeWindow) {
        const before = used.filter(w => w !== ended.next && !w.deleted && !w.minimized).pop();
        if (before && back.includes(before)) workspace.activeWindow = before;
    }
    ended = null;
}

function sendAway() {
    for (const w of workspace.windowList())
        if (isSteams(w) && !w.minimized && covers(workspace.activeWindow, w)) put(w, true);
}

const soon = new QTimer(), settled = new QTimer();
soon.interval = 50;
settled.interval = SETTLED;
soon.singleShot = settled.singleShot = true;
soon.timeout.connect(bringBack);
settled.timeout.connect(sendAway);

function look() {
    if (away.size && !soon.active) soon.start();
    settled.start();
}

function activated(w) {
    ended = front && w !== front && (front.deleted || front.minimized) ? { next: w } : null;
    if (!w) return look();                       // for a moment nothing has the focus
    front = w;
    if (w.normalWindow) {
        if (used.includes(w)) used.splice(used.indexOf(w), 1);
        used.push(w);
    }
    look();
}

function follow(w) {
    if (!w.normalWindow) return;
    w.fullScreenChanged.connect(look);
    w.frameGeometryChanged.connect(() => { if (w === front || away.has(w)) look(); });
    w.minimizedChanged.connect(() => {
        if (!w.minimized) away.delete(w);        // somebody brought it back by hand
        look();
    });
    look();
}

workspace.windowAdded.connect(follow);
workspace.windowRemoved.connect(w => {
    away.delete(w);
    if (used.includes(w)) used.splice(used.indexOf(w), 1);
    if (front === w) front = null;
    look();
});
workspace.windowActivated.connect(activated);
workspace.screensChanged.connect(look);
workspace.windowList().forEach(follow);
activated(workspace.activeWindow);
