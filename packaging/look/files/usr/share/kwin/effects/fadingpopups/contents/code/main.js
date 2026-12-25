// How menus, tooltips, lists and the volume sign come and go: they fade, and go in half the time. They do not move, since most of them open at the pointer and
// what is under it must stay under it. What opens from the bar moves; KWin does that in its effect "slidingpopups", which takes those first.
"use strict";

const moving = new Map();       // the pop-ups in motion, each with its animation

const others = ["ksmserver ksmserver", "ksmserver-logout-greeter ksmserver-logout-greeter", "ksplashqml ksplashqml", "kscreenlocker_greet kscreenlocker_greet"];

function isPopup(w) {
    if (others.includes(w.windowClass))
        return false;
    if (w.popupWindow || w.outline)
        return true;
    if (!w.managed)
        return !w.utility;      // a program for X11 that draws its own menus; the list under a browser's address is one that changes with each letter
    return w.splash || w.toolbar || w.onScreenDisplay || w.appletPopup;
}

const still = () => effects.animationTimeFactor === 0 || effects.hasActiveFullScreenEffect;

function fade(w, time, from, to) {
    moving.set(w, animate({window: w, duration: time, curve: QEasingCurve.OutCubic, type: Effect.Opacity, from: from, to: to})[0]);
}

function stop(w) {
    const running = moving.get(w);
    if (moving.delete(w))
        cancel(running);
}

effects.windowAdded.connect(w => {
    if (!still() && w.visible && isPopup(w) && effect.grab(w, Effect.WindowAddedGrabRole))
        fade(w, animationTime(200), 0, 1);
});

effects.windowClosed.connect(w => {
    if (still() || !w.visible || w.skipsCloseAnimation || !isPopup(w) || !effect.grab(w, Effect.WindowClosedGrabRole)) {
        stop(w);
        return;
    }
    // closed while it was still coming: it goes from where it is
    if (moving.has(w) && retarget(moving.get(w), 0, animationTime(100)))
        return;
    fade(w, animationTime(100), 1, 0);
});

effects.windowDataChanged.connect((w, role) => {
    if ((role === Effect.WindowAddedGrabRole || role === Effect.WindowClosedGrabRole) && moving.has(w) && effect.isGrabbed(w, role))
        stop(w);
});

effect.animationEnded.connect(w => moving.delete(w));
effects.screenLockingChanged.connect(() => Array.from(moving.keys()).forEach(w => stop(w)));
