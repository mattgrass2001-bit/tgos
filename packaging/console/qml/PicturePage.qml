// The TV: its size, its speed, HDR. What changes the size comes back by itself unless somebody says that it can be seen.
import QtQuick

Page {
    id: page
    property var screen: null
    property bool failed: false
    wait: !screen && !failed
    note: failed ? qsTr("The TV’s settings are on the desktop.") : ""
    readonly property var mode: screen?.modes.find(m => m.id === screen.mode) ?? null
    rows: !screen ? [] : [
        mode && { key: "size", text: qsTr("Resolution"), icon: "tv", value: size(mode), opens: true, act: sizes },
        mode && { key: "speed", text: qsTr("Refresh rate"), icon: "gauge", value: qsTr("%1 Hz").arg(Math.round(mode.hz)), opens: true, act: speeds },
        screen.hdr !== null && { key: "hdr", text: qsTr("HDR"), icon: "sun", toggled: screen.hdr ? 1 : 0, act: () => change({ hdr: !screen.hdr }) },
        screen.vrr !== null && { key: "vrr", text: qsTr("Variable refresh rate"), about: qsTr("The TV follows the game, so nothing tears"), icon: "refresh-cw", toggled: screen.vrr ? 1 : 0, act: () => change({ vrr: !screen.vrr }) }].filter(r => r)

    function size(m: var): string { return m.width + " × " + m.height }
    function got(answer: var): void { if (answer.error) { failed = !screen; if (screen) { host.say(qsTr("That didn’t work."), "circle-alert") } } else { screen = answer } }
    function change(what: var): void {
        ask("screen", Object.assign({ name: screen.name }, what), answer => { got(answer); if (what.mode && !answer.error) { host.keep(kept => ask(kept ? "keep" : "back", {}, () => ask("screen", { name: screen.name }, got))) } });
    }
    function sizes(): void {
        const best = {};
        for (const m of screen.modes) { if (m.height >= 720 && (!best[size(m)] || Math.abs(m.hz - mode.hz) < Math.abs(best[size(m)].hz - mode.hz))) { best[size(m)] = m } }
        host.choose(qsTr("Resolution"), Object.values(best).sort((a, b) => b.width * b.height - a.width * a.height).map(m => ({ text: size(m), marked: size(m) === size(mode), what: () => { if (size(m) !== size(mode)) { change({ mode: m.id }) } } })));
    }
    function speeds(): void {
        const best = {};
        for (const m of screen.modes) { if (size(m) === size(mode)) { best[Math.round(m.hz)] = m.id === mode.id ? m : best[Math.round(m.hz)] ?? m } }
        host.choose(qsTr("Refresh rate"), Object.values(best).sort((a, b) => b.hz - a.hz).map(m => ({ text: qsTr("%1 Hz").arg(Math.round(m.hz)), marked: m.id === mode.id, what: () => { if (m.id !== mode.id) { change({ mode: m.id }) } } })));
    }
    Component.onCompleted: ask("screen", {}, got)
}
