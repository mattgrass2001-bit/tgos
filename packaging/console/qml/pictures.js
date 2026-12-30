// Counts the pictures that the window in use hands over, for the performance overlay (Meter.qml). It runs in KWin and not in console mode: src/tgos/console/pictures.py loads it there while the overlay
// lies over a game, and takes it away again. KWin only says that a picture came. The script reads nothing of it, and asks nothing of the game.
//
// Each surface of a window is counted, and a game usually hands its pictures over on one. Two pictures within the same millisecond are two: a fast game's come together when KWin was busy.
//
// Its clock knows whole milliseconds. That is enough for the pictures of a second and for the longest wait between two, and too coarse for a "1% low" at 240 pictures a second, so nobody gets to see one.
"use strict";

const NAME = "org.tgos.ConsolePictures", PATH = "/org/tgos/Pictures", FACE = "org.tgos.Pictures1";
const DEAF = 5;                  // so many seconds without an answer, and nobody listens anymore
let of = null, pictures = 0, last = 0, longest = 0, from = Date.now(), unheard = 0;

function came() {
    const now = Date.now();
    if (last) { longest = Math.max(longest, now - last) }
    last = now;
    pictures++;
}
function begin(at) { pictures = last = longest = 0; from = at }
function leave() { if (of) { try { of.damaged.disconnect(came) } catch (e) { } of = null } }         // the window may have closed
function follow() {
    const w = workspace.activeWindow;
    if (w === of) { return }
    leave();
    begin(Date.now());
    if (w) { w.damaged.connect(came); of = w }
}
const second = new QTimer();
function tell() {
    const now = Date.now();
    if (now - from > 3 * second.interval) { begin(now); return }         // the PC slept
    const said = { pictures: pictures, ms: now - from, longest: Math.max(longest, last ? now - last : 0) };            // one that is still to come counts too: the game may stand still
    pictures = longest = 0;
    from = now;
    if (++unheard > DEAF) { second.stop(); workspace.windowActivated.disconnect(follow); leave(); return }
    callDBus(NAME, PATH, FACE, "Say", JSON.stringify(said), () => { unheard = 0 });
}
second.interval = 1000;
second.timeout.connect(tell);
workspace.windowActivated.connect(follow);
follow();
second.start();
