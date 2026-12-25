// How a window is minimized and comes back: it moves to its button in the bar, gets smaller in its own shape and fades out. Without a button it goes as it goes when
// it is closed, and comes as it comes when it opens. Pressed again on the way, it turns around where it is.
"use strict";

const moving = new Map();       // the windows in motion, each with its animations (size, place, opacity) and whether it comes back

const still = () => effects.animationTimeFactor === 0 || effects.hasActiveFullScreenEffect;
const pair = (a, b) => ({value1: a, value2: b});
const shown = [pair(1, 1), pair(0, 0), 1];

// where it is when it is minimized: size, place, opacity
function away(w, small) {
    const from = w.geometry, to = w.iconGeometry;
    if (!(to.width > 0 && to.height > 0))
        return [pair(small, small), pair(0, 0), 0];
    const scale = Math.min(1, Math.max(to.width / from.width, to.height / from.height));
    return [pair(scale, scale), pair(to.x + to.width / 2 - from.x - from.width / 2, to.y + to.height / 2 - from.y - from.height / 2), 0];
}

function stop(w) {
    const running = moving.get(w);
    if (!running)
        return;
    moving.delete(w);
    w.setData(Effect.WindowForceBlurRole, null);
    for (const id of running.ids)
        cancel(id);
}

function turn(running, to, time) {
    return running.ids.every((id, i) => retarget(id, to[i], time));
}

function changed(w) {
    if (still() || !w.onCurrentDesktop) {
        stop(w);
        return;
    }
    const back = !w.minimized;
    const button = w.iconGeometry.width > 0 && w.iconGeometry.height > 0;
    const time = animationTime(back || button ? 200 : 100);
    const ends = back ? [away(w, 0.96), shown] : [shown, away(w, 1)];
    const running = moving.get(w);
    if (running && turn(running, ends[1], time)) {
        running.back = back;
        return;
    }
    stop(w);
    w.setData(Effect.WindowForceBlurRole, true);
    moving.set(w, {back: back, ids: animate({
        window: w, duration: time, curve: QEasingCurve.OutCubic,
        animations: [Effect.Scale, Effect.Translation, Effect.Opacity].map((type, i) => ({type: type, from: ends[0][i], to: ends[1][i]}))
    })});
}

function watch(w) {
    w.minimizedChanged.connect(() => changed(w));
}

effects.stackingOrder.forEach(watch);
effects.windowAdded.connect(watch);

// closed while it was coming back: it goes on to its place and fades out from what is seen of it now. The effect "scale" would begin with the whole window.
effects.windowClosed.connect(w => {
    const running = moving.get(w);
    if (!running || !running.back)
        return;                 // closed while it was going: it goes on
    if (still() || w.skipsCloseAnimation || !turn(running, [shown[0], shown[1], 0], animationTime(100)) || !effect.grab(w, Effect.WindowClosedGrabRole, true))
        stop(w);
});

effect.animationEnded.connect(w => {
    if (moving.delete(w))
        w.setData(Effect.WindowForceBlurRole, null);
});

effects.screenLockingChanged.connect(() => Array.from(moving.keys()).forEach(w => stop(w)));
