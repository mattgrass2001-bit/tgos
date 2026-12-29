import QtQuick

Page {
    id: page
    property var start: null
    property var button: null
    wait: !start || !button
    rows: wait ? [] : [
        { key: "start", text: qsTr("Start in console mode after signing in"), icon: "tv", toggled: start.on ? 1 : 0, act: () => turn("start") },
        { key: "button", text: qsTr("Hold the center button to open it"), about: qsTr("5 seconds, on the desktop"), icon: "gamepad-2", toggled: button.on ? 1 : 0, act: () => turn("button") },
        { key: "desktop", text: qsTr("Go to the desktop"), icon: "monitor", act: () => host.desktop() }]
    function turn(what: string): void { ask(what, { on: !page[what].on }, answer => { if (answer.error) { host.say(qsTr("That didn’t work."), "circle-alert") } else { page[what] = answer } }) }
    // The same two switches are in Settings on the desktop, whose window can be open beside console mode
    function look(): void { for (const what of ["start", "button"]) { ask(what, {}, answer => page[what] = answer.error ? page[what] ?? { on: false } : answer) } }
    Connections { target: page.host; function onActiveChanged(): void { if (page.host.active) { page.look() } } }
    Component.onCompleted: look()
}
