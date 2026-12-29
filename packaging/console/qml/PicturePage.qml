// The TV: its size, its speed, HDR. What changes the size comes back by itself unless somebody says that it can be seen.
import QtQuick

Page {
    id: page
    property var screen: null
    property bool failed: false
    property string changing             // the line whose press the TV is still busy with
    wait: !screen && !failed
    note: failed ? qsTr("Your TV’s settings can’t be read here. They’re on the desktop too.") : screen?.same?.length ? qsTr("Your screens show the same picture. Pick the one to change under “Screen”.") : ""
    readonly property var mode: screen?.modes.find(m => m.id === screen.mode) ?? null
    rows: !screen ? [] : [
        screen.same?.length > 0 && { key: "which", text: qsTr("Screen"), icon: "monitor", value: socket(screen.name), opens: true, act: which },
        mode && { key: "size", text: qsTr("Resolution"), icon: "tv", value: size(mode), opens: true, busy: changing === "mode", act: sizes },
        mode && { key: "speed", text: qsTr("Refresh rate"), icon: "gauge", value: qsTr("%1 Hz").arg(Math.round(mode.hz)), opens: true, busy: changing === "mode", act: speeds },
        screen.hdr !== null && { key: "hdr", text: qsTr("HDR"), icon: "sun", toggled: screen.hdr ? 1 : 0, busy: changing === "hdr", act: () => change({ hdr: !screen.hdr }) },
        screen.vrr !== null && { key: "vrr", text: qsTr("Variable refresh rate"), about: qsTr("The TV follows the game, so nothing tears"), icon: "refresh-cw", toggled: screen.vrr ? 1 : 0, busy: changing === "vrr", act: () => change({ vrr: !screen.vrr }) }].filter(r => r)

    // The TV that shows the monitor's picture is no screen of its own for the window that we are on. So the one to change is chosen by its socket
    function socket(name: string): string {
        const [, kind, number] = /^(HDMI|DP|eDP|DVI|VGA)(?:-[A-Z])?-(\d+)$/.exec(name) ?? [];
        return !kind ? name : kind === "eDP" ? qsTr("Built-in screen") : (kind === "DP" ? "DisplayPort" : kind) + " " + number;
    }
    function which(): void { host.choose(qsTr("Which screen?"), [screen.name, ...screen.same].sort().map(name => ({ text: socket(name), marked: name === screen.name, what: () => { if (name !== screen.name) { ask("screen", { name: name }, got) } } }))) }
    function size(m: var): string { return m.width + " × " + m.height }
    function got(answer: var): void { changing = ""; if (answer.error) { failed = !screen; if (screen) { host.say(qsTr("That didn’t work."), "circle-alert"); look(screen.name) } } else { screen = answer } }
    // Shows what a screen has now, or, when it is gone, what the one has that we are on. Somebody who sees nothing plugs the TV in elsewhere
    function look(name: string): void { ask("screen", { name: name }, answer => { if (!answer.error) { screen = answer } else if (name !== plugged) { look(plugged) } }) }
    function change(what: var): void {
        if (changing) { return }
        changing = Object.keys(what)[0];
        const mine = life;               // the window asks whether the picture can be seen, also when this page is gone by then
        host.picture(Object.assign({ name: screen.name }, what), answer => { if (!mine.over) { got(answer) } });
    }
    function sizes(): void {
        const best = {};
        for (const m of screen.modes) { if (m.height >= 720 && (!best[size(m)] || Math.abs(m.hz - mode.hz) < Math.abs(best[size(m)].hz - mode.hz))) { best[size(m)] = m } }
        host.choose(qsTr("Resolution"), Object.values(best).sort((a, b) => b.width - a.width || b.height - a.height).map(m => ({ text: size(m), marked: size(m) === size(mode), what: () => { if (size(m) !== size(mode)) { change({ mode: m.id }) } } })));
    }
    function speeds(): void {
        const best = {};
        for (const m of screen.modes) { if (size(m) === size(mode)) { best[Math.round(m.hz)] = m.id === mode.id ? m : best[Math.round(m.hz)] ?? m } }
        host.choose(qsTr("Refresh rate"), Object.values(best).sort((a, b) => b.hz - a.hz).map(m => ({ text: qsTr("%1 Hz").arg(Math.round(m.hz)), marked: m.id === mode.id, what: () => { if (m.id !== mode.id) { change({ mode: m.id }) } } })));
    }
    Component.onCompleted: ask("screen", { name: Screen.name }, got)        // the one we are on, which need not be the first in the PC's list
    readonly property string plugged: Screen.name
    onPluggedChanged: if (plugged && screen) { look(plugged) }
}
