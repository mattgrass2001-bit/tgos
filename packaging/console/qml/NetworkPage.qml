// The networks in reach and the cable. What happens to them is in Wifi.qml: passwords and saved networks are the same as on the desktop.
import QtQuick

Page {
    id: page
    readonly property var wifi: host.wifi
    readonly property var nets: wifi ? wifi.all.filter(n => n.cable ? n.active || n.busy : n.wireless && n.name !== "").sort((a, b) => a.index - b.index) : []
    property bool settled: false
    wait: !settled && nets.length === 0 && !!wifi?.there && wifi.on
    note: nets.length > 0 || wait ? "" : !wifi?.there ? qsTr("Plug in a network cable.") : !wifi.on ? "" : qsTr("No networks in reach.")
    rows: (wifi?.there ? [{ key: "wifi", text: qsTr("Wi-Fi"), icon: wifi.on ? "wifi" : "wifi-off", toggled: wifi.on ? 1 : 0, act: () => wifi.turn(!wifi.on) }] : []).concat(nets.map((n, i) => ({
        key: nets.findIndex(o => o.key === n.key) === i ? n.key : n.key + " " + n.model.Uuid, text: n.name, icon: n.drawing, value: n.busy ? qsTr("Connecting…") : wifi.failed === n.key ? qsTr("Couldn’t connect") : n.free && !n.active ? qsTr("No password") : "",
        marked: n.active, busy: n.busy, act: () => press(n) })))

    function press(net: var): void {
        const key = net.key, name = net.name, connect = password => { const n = wifi.find(key); if (n) { wifi.connect(n, password) } else { host.say(qsTr("That network is gone."), "wifi-off") } };
        if (net.active) {
            const options = [{ text: qsTr("Disconnect"), icon: "wifi-off", what: () => { const n = wifi.find(key); if (n) { wifi.leave(n) } } }];
            if (!net.cable) { options.push({ text: qsTr("Forget this network"), icon: "trash-2", what: () => { const n = wifi.find(key); if (n) { wifi.forget(n) } } }) }
            host.choose(name, options);
        }
        else if (net.busy) { wifi.leave(net) }
        else if (net.company) { host.say(qsTr("Set this one up on the desktop first."), "monitor") }
        else if (net.locked) { host.type({ title: qsTr("Password for %1").arg(name), secret: true, least: net.old ? 5 : 8, most: 64 }, connect) }
        else if (net.free && !net.saved) { host.question({ title: qsTr("Join %1?").arg(name), text: qsTr("It has no password, so anyone nearby can join it too."), stay: qsTr("Not now"), go: qsTr("Join"), icon: "wifi" }, () => connect("")) }
        else { connect("") }
    }
    Timer { interval: 4000; running: true; onTriggered: page.settled = true }
}
