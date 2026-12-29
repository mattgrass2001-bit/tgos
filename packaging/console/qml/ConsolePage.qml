import QtQuick

Page {
    id: page
    property var start: null
    wait: !start
    rows: !start ? [] : [
        { key: "start", text: qsTr("Start in console mode after signing in"), icon: "tv", toggled: start.on ? 1 : 0, act: () => ask("start", { on: !start.on }, answer => { if (answer.error) { host.say(qsTr("That didn’t work."), "circle-alert") } else { start = answer } }) },
        { key: "desktop", text: qsTr("Go to the desktop"), icon: "monitor", act: () => host.desktop() }]
    Component.onCompleted: ask("start", {}, answer => start = answer.error ? { on: false } : answer)
}
