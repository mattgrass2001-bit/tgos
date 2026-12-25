// How a window grows to the whole screen, to a half or a quarter of it, and back: from the old place and size to the new ones. On its way to the whole screen what it showed
// before fades into what it shows now. On its way back it shows at once what it shows now: two pictures of one window with their borders in different places look like a ghost.
"use strict";

const moving = new Map();       // the windows in motion or about to be: the animations of size, picture and ways, and when a new size was asked for that has not come yet

const still = () => effects.animationTimeFactor === 0 || effects.hasActiveFullScreenEffect;
const pair = (a, b) => ({value1: a, value2: b});
const time = () => animationTime(200);

function stop(w) {
    const m = moving.get(w);
    if (!m)
        return;
    moving.delete(w);
    w.setData(Effect.WindowForceBlurRole, null);
    for (const id of [m.size, m.picture].concat(m.ways)) {
        if (id !== undefined)
            cancel(id);
    }
}

// From the geometry before to the one of now. KWin counts a way from the place of now, so each change adds one that begins at the place before, and the ones still
// running go on to their end. Together they begin where the window is seen, also when the button is pressed again on the way.
function go(w, m, before) {
    const now = w.geometry;
    const size = pair(now.width, now.height);
    m.asked = 0;
    m.ended = false;
    const parts = [{type: Effect.Translation, to: pair(0, 0),
                    from: pair(before.x + before.width / 2 - now.x - now.width / 2, before.y + before.height / 2 - now.y - now.height / 2)}];
    if (m.size === undefined || !retarget(m.size, size, time()))
        parts.push({type: Effect.Size, from: pair(before.width, before.height), to: size});
    m.ways = m.ways.filter(id => retarget(id, pair(0, 0), time()));
    // KWin stretches the picture of before over the shadow too. A program that draws its own frame has a shadow only as long as it is not maximized, so that picture
    // would stand around the window as a see-through second one.
    if (m.picture !== undefined && w.hasDecoration && now.width * now.height > before.width * before.height)
        retarget(m.picture, 1, time());
    else if (m.picture !== undefined) {
        cancel(m.picture);
        m.picture = undefined;
    }
    w.setData(Effect.WindowForceBlurRole, true);
    // keepAlive: a window that is closed on the way goes at the time of its own motion, and is not held here
    const ids = animate({window: w, duration: time(), curve: QEasingCurve.OutCubic, keepAlive: false, animations: parts});
    m.ways.push(ids[0]);
    if (ids.length > 1)
        m.size = ids[1];
}

// Put into a half, a quarter or a tile, or taken out of it. KWin says no word about it; but the place changes, or the window has half of the screen's width at one of its
// sides. And nobody pulls at a window: at the line between two halves, one of them follows the other. A program that changes the size of its own window is left alone, or
// a dialog that unfolds would look squashed for as long as it does: KWin keeps the middle of such a window where it was, and lets one direction go at the screen's edge.
// Only what fills the screen from side to side, or from top to bottom, keeps its middle otherwise.
function placed(w, before) {
    const now = w.geometry, screen = w.screen.geometry;
    if ((Math.abs(2 * (before.x - now.x) + before.width - now.width) <= 2 && before.width !== now.width && now.width < 0.9 * screen.width)
        || (Math.abs(2 * (before.y - now.y) + before.height - now.height) <= 2 && before.height !== now.height && now.height < 0.8 * screen.height))
        return false;
    const half = g => Math.abs(2 * g.width - screen.width) <= 2 && (g.x === screen.x || Math.abs(g.x + g.width - screen.x - screen.width) <= 1);
    return !w.move && !w.resize && !still() && w.visible && (before.x !== now.x || before.y !== now.y || half(before) || half(now))
        && (w.hasDecoration || (w.waylandClient && w.normalWindow && w.moveable && !w.popupWindow && !w.windowClass.startsWith("plasmashell ")))
        && !effects.stackingOrder.some(x => x.move || x.resize);
}

function watch(w) {
    // The window is asked for another size, and answers a moment later. Until then its picture of now stays; after half a second it is let go.
    w.windowMaximizedStateAboutToChange.connect(() => {
        if (still() || !w.visible)
            return;
        if (!moving.has(w) || moving.get(w).ended) {
            moving.set(w, {ways: [], picture: animate({
                window: w, duration: 500, curve: QEasingCurve.OutCubic, keepAlive: false, animations: [{type: Effect.CrossFadePrevious, from: 0, to: 0}]
            })[0]});
        }
        moving.get(w).asked = Date.now();
    });
    w.windowFrameGeometryChanged.connect((window, before) => {
        const grown = before.width !== w.geometry.width || before.height !== w.geometry.height;
        if (moving.has(w) && moving.get(w).ended && Date.now() - moving.get(w).asked > 2000)
            moving.delete(w);   // asked for twice in a row, and the program answered neither, since its size was right already
        if (!(grown && moving.has(w)) && !placed(w, before))
            return;             // a person moves it, and a motion that it has goes along
        if (!moving.has(w))
            moving.set(w, {ways: []});
        const m = moving.get(w);
        if (w.resize)
            stop(w);            // a person pulls at its edge
        else
            go(w, m, before);
    });
    w.windowMaximizedStateChanged.connect(() => {
        const m = moving.get(w);
        if (!m)
            return;
        m.asked = 0;
        if (m.size === undefined && m.picture !== undefined)
            retarget(m.picture, 1, time());     // it has the same size as before
    });
    // the effect "fullscreen" has it from here
    w.windowFullScreenChanged.connect(() => stop(w));
}

effects.stackingOrder.forEach(watch);
effects.windowAdded.connect(watch);
effects.windowDeleted.connect(w => moving.delete(w));

// all of a window's animations end with the same picture; only the one that waits ends alone
effect.animationEnded.connect(w => {
    const m = moving.get(w);
    if (!m)
        return;
    w.setData(Effect.WindowForceBlurRole, null);
    if (m.asked)
        moving.set(w, {ways: [], asked: m.asked, ended: true});
    else
        moving.delete(w);
});

effects.screenLockingChanged.connect(() => Array.from(moving.keys()).forEach(w => stop(w)));
