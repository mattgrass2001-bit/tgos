// How a window comes and goes. It comes from a little smaller and fades in. It goes in half the time and fades out where it is.
// This stands in the place of KDE's effect, under the same name: so what a person set for it counts, and a version without the look has KDE's own again.
// The other effects of this folder that have a main.js do the same. Their metadata.json is KDE's.
"use strict";

const moving = new Map();       // the windows in motion, each with its animations: size, opacity

// the lock screen, the logout screen and the picture between signing in and the desktop have a motion of their own
const others = ["ksmserver ksmserver", "ksmserver-logout-greeter ksmserver-logout-greeter", "ksplashqml ksplashqml", "kscreenlocker_greet kscreenlocker_greet"];

function isWindow(w) {
    if (others.includes(w.windowClass) || w.lockScreen || w.outline)
        return false;
    if (w.windowClass === "spectacle org.kde.spectacle" && w.tag === "region-editor")
        return false;           // the still picture of the screen that a part is chosen from: it has to stand at once
    if (w.windowClass.startsWith("plasmashell "))
        return w.hasDecoration; // the desktop, the bar and what opens from it have none; a settings window has
    return w.hasDecoration || (w.managed && !w.popupWindow && (w.normalWindow || w.dialog));
}

// nothing moves when animations are off, and nothing on its own while the overview or the like has the screen
const still = () => effects.animationTimeFactor === 0 || effects.hasActiveFullScreenEffect;

// KWin leaves out what is blurred behind a window while the window moves, unless it is told not to
function keepBlur(w, on) {
    w.setData(Effect.WindowForceBlurRole, on);
    w.setData(Effect.WindowForceBackgroundContrastRole, on);
}

function start(w, time, scale, opacity) {
    keepBlur(w, true);
    moving.set(w, animate({
        window: w, duration: time, curve: QEasingCurve.OutCubic,
        animations: [{type: Effect.Scale, from: scale[0], to: scale[1]}, {type: Effect.Opacity, from: opacity[0], to: opacity[1]}]
    }));
}

function stop(w) {
    const running = moving.get(w);
    if (!running)
        return;
    moving.delete(w);
    keepBlur(w, null);          // before the end of the animations: they hold a window that is closed, and it is gone after that
    for (const id of running)
        cancel(id);
}

effects.windowAdded.connect(w => {
    if (still() || !w.visible || !isWindow(w) || effect.isGrabbed(w, Effect.WindowAddedGrabRole))
        return;
    // a game that opens over the whole screen only fades in: smaller, it would show the desktop around it
    start(w, animationTime(effect.readConfig("Duration", 0) || 200), [w.fullScreen ? 1 : effect.readConfig("InScale", 0.96), 1], [0, 1]);
});

effects.windowClosed.connect(w => {
    if (still() || !w.visible || w.skipsCloseAnimation || !isWindow(w) || effect.isGrabbed(w, Effect.WindowClosedGrabRole)) {
        stop(w);
        return;
    }
    const time = animationTime(Math.round((effect.readConfig("Duration", 0) || 200) / 2));
    const scale = effect.readConfig("OutScale", 1);
    const coming = moving.get(w);
    // closed while it was still coming: it turns around where it is
    if (coming && retarget(coming[0], scale, time) && retarget(coming[1], 0, time))
        return;
    stop(w);
    start(w, time, [1, scale], [1, 0]);
});

// another effect takes the window: it has the last word
effects.windowDataChanged.connect((w, role) => {
    if ((role === Effect.WindowAddedGrabRole || role === Effect.WindowClosedGrabRole) && moving.has(w) && effect.isGrabbed(w, role))
        stop(w);
});

effect.animationEnded.connect(w => {
    if (moving.delete(w))
        keepBlur(w, null);
});

// behind the lock screen no window is painted, so a motion would never end there
effects.screenLockingChanged.connect(() => Array.from(moving.keys()).forEach(w => stop(w)));
