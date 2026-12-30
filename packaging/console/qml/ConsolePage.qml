import QtQuick

Page {
    id: page
    property var start: null
    property var button: null
    property var password: null
    wait: !start || !button || !password
    rows: wait ? [] : [
        { key: "start", text: qsTr("Start in console mode after signing in"), icon: "tv", toggled: start.on ? 1 : 0, act: () => turn("start") },
        { key: "button", text: qsTr("Hold the center button to open it"), about: qsTr("3 seconds, on the desktop"), icon: "gamepad-2", toggled: button.on ? 1 : 0, act: () => turn("button") },
        ...password.fixed ? [] : [{ key: "password", text: qsTr("Ask for your password after sleep and breaks"), icon: "lock", toggled: password.on ? 1 : 0, act: () => password.on ? sure() : turn("password") }],
        ...host.meter ? [{ key: "overlay", text: qsTr("Performance overlay"), about: qsTr("Over a game, at the top left"), icon: "gauge", value: host.meter.word, act: () => host.meter.next(), turn: x => host.meter.turn(x) }] : [],
        { key: "desktop", text: qsTr("Go to the desktop"), icon: "monitor", act: () => host.desktop() }]
    function turn(what: string): void { ask(what, { on: !page[what].on }, answer => { if (answer.error) { host.say(qsTr("That didn’t work."), "circle-alert") } else { page[what] = answer } }) }
    function sure(): void { host.question({ title: qsTr("Open without a password?"), text: qsTr("Anyone who wakes this PC gets into your account, on the desktop too."), stay: qsTr("Keep asking"), go: qsTr("Don’t ask"), icon: "lock-open" }, () => turn("password")) }
    // All of them are in Settings on the desktop too, whose window can be open beside console mode. Without an answer the one for the password isn't there: nobody knows what it would change
    function look(): void { for (const what of ["start", "button", "password"]) { ask(what, {}, answer => page[what] = answer.error ? page[what] ?? { on: false, fixed: true } : answer) } }
    Connections { target: page.host; function onActiveChanged(): void { if (page.host.active) { page.look() } } }
    Component.onCompleted: look()
}
