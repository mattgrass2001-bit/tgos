// Controllers, headphones and remotes, from KDE's own part for Bluetooth.
import QtQuick
import org.kde.bluezqt as BluezQt

Page {
    id: page
    readonly property var manager: BluezQt.Manager
    readonly property bool there: manager.adapters.length > 0
    readonly property bool on: manager.bluetoothOperational
    wait: !(there && manager.operational) && !settled
    property bool settled: false
    property bool looking: false         // for something new
    property var busy: ({})              // address: true
    note: wait || there ? looking ? qsTr("Xbox: hold the small button on top until the Xbox button blinks fast.\nPlayStation: hold Create and the PlayStation button until the light blinks.") : "" : qsTr("This PC has no Bluetooth. A controller works with a cable too.")
    rows: {
        if (wait || !there) { return [] }
        const out = [{ key: "bluetooth", text: qsTr("Bluetooth"), icon: "bluetooth", toggled: on ? 1 : 0, act: turn }];
        if (!on) { return out }
        const all = manager.devices.filter(d => d.name !== "" || d.friendlyName !== ""), mine = all.filter(d => d.paired).sort((a, b) => b.connected - a.connected || a.name.localeCompare(b.name));
        for (const d of mine) { out.push({ key: d.address, text: called(d), icon: drawing(d), value: busy[d.address] ? "" : d.battery ? d.battery.percentage + "%" : "", marked: d.connected, busy: !!busy[d.address], act: () => press(d) }) }
        out.push({ key: "add", first: true, text: looking ? qsTr("Looking for new ones…") : qsTr("Add a controller or headphones"), icon: "plus", busy: looking, act: () => looking ? stop() : look() });
        if (looking) { for (const d of all.filter(d => !d.paired && drawing(d) !== "bluetooth").sort((a, b) => a.address.localeCompare(b.address))) { out.push({ key: d.address, text: called(d), icon: drawing(d), busy: !!busy[d.address], act: () => add(d) }) } }
        return out;
    }
    function called(d: var): string { return plain(d.friendlyName || d.name) || qsTr("Device without a name") }
    function drawing(d: var): string { return /gaming/.test(d.icon) ? "gamepad-2" : /audio|headset|headphone/.test(d.icon) ? "headphones" : /input|remote/.test(d.icon) ? "keyboard" : "bluetooth" }
    function mark(d: var, is: bool): void { const all = Object.assign({}, busy); if (is) { all[d.address] = true } else { delete all[d.address] } busy = all }
    function after(call: var, d: var, done: var): void { mark(d, true); call.finished.connect(() => { mark(d, false); done(!call.error) }) }

    function turn(): void {
        const mine = on && manager.devices.some(d => d.connected && drawing(d) === "gamepad-2");
        if (!mine) { set(!on); return }
        host.question({ title: qsTr("Turn off Bluetooth?"), text: qsTr("Your controller turns off with it. You’ll need a cable or a keyboard to turn it on again."), stay: qsTr("Leave it on"), go: qsTr("Turn off"), icon: "bluetooth" }, () => set(false));
    }
    function set(to: bool): void { stop(); manager.bluetoothBlocked = !to; manager.adapters.forEach(a => a.powered = to) }
    function look(): void { looking = true; manager.adapters.forEach(a => { if (a.powered) { a.startDiscovery() } }); enough.restart() }
    function stop(): void { if (looking) { looking = false; manager.adapters.forEach(a => { if (a.discovering) { a.stopDiscovery() } }) } }
    function connect(d: var): void { const name = called(d); after(d.connectToDevice(), d, ok => host.say(ok ? qsTr("Connected to %1").arg(name) : qsTr("Couldn’t connect. Turn %1 on first.").arg(name), ok ? drawing(d) : "circle-alert")) }
    function press(d: var): void {
        if (busy[d.address]) { return }
        host.choose(called(d), [d.connected ? { text: qsTr("Disconnect"), icon: "x", what: () => after(d.disconnectFromDevice(), d, ok => {}) } : { text: qsTr("Connect"), icon: "bluetooth", what: () => connect(d) },
            { text: qsTr("Forget it"), about: qsTr("Pair it again to use it here"), icon: "trash-2", what: () => d.adapter.removeDevice(d) }]);
    }
    function add(d: var): void {
        if (busy[d.address]) { return }
        const name = called(d);
        after(d.pair(), d, ok => {
            if (!ok) { host.say(qsTr("Couldn’t add %1. Make its light blink again.").arg(name), "circle-alert"); return }
            d.trusted = true;                // so that it comes back by itself when it is turned on
            stop();
            connect(d);
        });
    }
    Component.onDestruction: stop()
    Connections { target: page.host; function onActiveChanged(): void { if (!page.host.active) { page.stop() } } }       // a game is in front now, and a search costs it Wi-Fi and Bluetooth time
    Timer { interval: 3000; running: true; onTriggered: page.settled = true }
    Timer { id: enough; interval: 120000; onTriggered: page.stop() }
}
