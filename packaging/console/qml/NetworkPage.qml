// The networks in reach and the cable. What happens to them is in Wifi.qml and Joining.qml: passwords and saved networks are the same as on the desktop.
import QtQuick

Page {
    id: page
    readonly property var wifi: host.wifi
    readonly property var nets: wifi ? wifi.all.filter(n => n.cable || n.wireless && n.name !== "").sort((a, b) => a.index - b.index).filter((n, i, all) => !(n.cable || n.fresh) || all.findIndex(o => o.place === n.place) === i) : []
    property bool settled: false
    wait: !settled && nets.length === 0 && !!wifi?.there && wifi.on
    note: nets.length > 0 || wait ? "" : !wifi?.there ? qsTr("Plug in a network cable.") : !wifi.on ? "" : qsTr("No networks in reach.")
    rows: (wifi?.there ? [{ key: "wifi", text: qsTr("Wi-Fi"), icon: wifi.on ? "wifi" : "wifi-off", toggled: wifi.on ? 1 : 0, act: () => wifi.turn(!wifi.on) }] : []).concat(nets.map((n, i) => ({
        key: nets.findIndex(o => o.key === n.key) === i ? n.key : n.key + " " + n.model.Uuid, text: n.name, icon: n.drawing, value: said(n), marked: n.active, busy: n.busy, act: () => press(n) })))

    function said(net: var): string {
        if (net.busy) { return net.ending ? qsTr("Disconnecting…") : qsTr("Connecting…") }
        return net.active ? "" : net.failed ? qsTr("Couldn’t connect") : net.cable ? qsTr("Not connected") : net.free ? qsTr("No password") : "";
    }
    function press(net: var): bool {
        const key = net.key, name = net.name, least = net.old ? 5 : 8, on = what => () => { const n = wifi.find(key); if (n) { what(n) } else { host.say(qsTr("That network is gone."), "wifi-off") } }, connect = password => on(n => wifi.connect(n, password))();
        const type = () => host.type({ title: qsTr("Password for %1").arg(name), secret: true, least: least, most: 64 }, connect);
        const forget = { text: qsTr("Forget this network"), icon: "trash-2", what: () => host.question({ title: qsTr("Forget %1?").arg(name), text: net.secret ? qsTr("You’ll need its password to join it again.") : net.company ? qsTr("You’ll need the desktop to set it up again.") : qsTr("Your PC won’t join it by itself anymore."),
            stay: qsTr("Keep it"), go: qsTr("Forget it"), icon: "trash-2" }, on(n => wifi.forget(n))) };
        if (net.active) { host.choose(name, [{ text: qsTr("Disconnect"), icon: net.cable ? "x" : "wifi-off", what: on(n => wifi.leave(n)) }].concat(net.cable ? [] : [forget])) }
        else if (net.busy) { if (net.ending) { return false } wifi.leave(net) }
        else if (net.saved && !net.cable && net.failed) {       // the password may be another one by now
            host.choose(name, [{ text: qsTr("Try again"), icon: "refresh-cw", what: () => connect("") }].concat(net.secret ? [{ text: qsTr("Type the password again"), icon: "keyboard", what: type }] : [], [forget]));
        }
        else if (net.company && !net.saved) { host.desktop(null, { title: qsTr("%1 needs the desktop").arg(name), text: qsTr("It asks for more than a password. Set it up there once, and it works here too.") }) }
        else if (net.locked) { type() }
        else if (net.free && !net.saved) { host.question({ title: qsTr("Join %1?").arg(name), text: qsTr("It has no password, so anyone nearby can join it too."), stay: qsTr("Not now"), go: qsTr("Join"), icon: "wifi" }, () => connect("")) }
        else { connect("") }
        return true;
    }
    Timer { interval: 4000; running: true; onTriggered: page.settled = true }
}
