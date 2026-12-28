// How a window goes to full screen and back: the same motion as in the effect "maximize", from the old place and size to the new ones.
"use strict";

const moving = new Map();       // the windows in motion: the animations of size, picture and ways
let last = {at: 0};             // the last change of a size: KWin tells it just before it tells that the window is full screen

const still = () => effects.animationTimeFactor === 0 || effects.hasActiveFullScreenEffect;
const pair = (a, b) => ({value1: a, value2: b});
const time = () => animationTime(200);

function stop(w) {
    const m = moving.get(w);
    if (!m)
        return;
    moving.delete(w);
    w.setData(Effect.WindowForceBlurRole, null);
    for (const id of [m.size, m.picture].concat(m.ways))
        cancel(id);
}

// a way from the place before to the one of now, as "maximize" does it
function way(w, before) {
    const now = w.geometry;
    return {type: Effect.Translation, to: pair(0, 0),
            from: pair(before.x + before.width / 2 - now.x - now.width / 2, before.y + before.height / 2 - now.y - now.height / 2)};
}

function run(w, parts) {
    w.setData(Effect.WindowForceBlurRole, true);
    return animate({window: w, duration: time(), curve: QEasingCurve.OutCubic, keepAlive: false, animations: parts});
}

function watch(w) {
    w.windowFrameGeometryChanged.connect((window, before) => {
        const now = w.geometry;
        if (before.width === now.width && before.height === now.height)
            return;
        const m = moving.get(w);
        if (!m)
            last = {window: w, at: Date.now(), before: {x: before.x, y: before.y, width: before.width, height: before.height}};
        else if (w.resize || !retarget(m.size, pair(now.width, now.height), time()))
            stop(w);
        else {                  // another size on the way: it turns around where it is
            m.ways = m.ways.filter(id => retarget(id, pair(0, 0), time())).concat(run(w, [way(w, before)]));
            retarget(m.picture, 1, time());
        }
    });
    w.windowFullScreenChanged.connect(() => {
        // a game without a frame has the size of the screen already: then nothing moves
        if (still() || !w.visible || moving.has(w) || last.window !== w || Date.now() - last.at > 50)
            return;
        const before = last.before, now = w.geometry;
        const ids = run(w, [
            {type: Effect.Size, from: pair(before.width, before.height), to: pair(now.width, now.height)},
            {type: Effect.CrossFadePrevious, from: 0, to: 1},
            way(w, before)]);
        moving.set(w, {size: ids[0], picture: ids[1], ways: [ids[2]]});
    });
}

effects.stackingOrder.forEach(watch);
effects.windowAdded.connect(watch);
effects.windowDeleted.connect(w => moving.delete(w));

effect.animationEnded.connect(w => {
    if (moving.delete(w))
        w.setData(Effect.WindowForceBlurRole, null);
});

effects.screenLockingChanged.connect(() => Array.from(moving.keys()).forEach(w => stop(w)));
