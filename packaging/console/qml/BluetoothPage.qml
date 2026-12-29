// Controllers, headphones and remotes, from KDE's own part for Bluetooth. What is being done with one of them is in Pairing.qml.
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
    property var pairing: null
    readonly property var busy: pairing?.busy ?? ({})
    note: wait || there ? looking ? qsTr("Xbox: hold the small button on top until the Xbox button blinks fast.\nPlayStation: hold Create and the PlayStation button until the light blinks.") : "" : qsTr("This PC has no Bluetooth. A controller works with a cable too.")
    rows: {
        if (wait || !there) { return [] }
        const out = [{ key: "bluetooth", text: qsTr("Bluetooth"), icon: "bluetooth", toggled: on ? 1 : 0, act: turn }];
        if (!on) { return out }
        const all = manager.devices.filter(d => d.name !== "" || d.friendlyName !== ""), mine = all.filter(d => d.paired).sort((a, b) => b.connected - a.connected || a.name.localeCompare(b.name));
        for (const d of mine) { out.push({ key: d.ubi, text: called(d), icon: drawing(d), value: busy[d.ubi] ? "" : d.battery ? d.battery.percentage + "%" : "", marked: d.connected, busy: !!busy[d.ubi], act: () => press(d) }) }
        out.push({ key: "add", first: true, text: looking ? qsTr("Looking for new ones…") : qsTr("Add a controller or headphones"), icon: "plus", busy: looking, act: () => looking ? stop() : look() });
        for (const d of all.filter(d => !d.paired && (looking && drawing(d) !== "bluetooth" || busy[d.ubi])).sort((a, b) => a.address.localeCompare(b.address))) { out.push({ key: d.ubi, text: called(d), icon: drawing(d), busy: !!busy[d.ubi], act: () => add(d) }) }
        return out;
    }
    function called(d: var): string { return plain(d.friendlyName || d.name) || qsTr("Device without a name") }
    function drawing(d: var): string { return /gaming/.test(d.icon) ? "gamepad-2" : /audio|headset|headphone/.test(d.icon) ? "headphones" : /input|remote/.test(d.icon) ? "keyboard" : "bluetooth" }
    function hand(d: var): bool { return d.connected && drawing(d) === "gamepad-2" }        // a controller that somebody may be holding

    function turn(): void {
        const mine = on && manager.devices.some(hand);
        if (!mine) { set(!on); return }
        host.question({ title: qsTr("Turn off Bluetooth?"), text: qsTr("Your controller turns off with it. You’ll need a cable or a keyboard to turn it on again."), stay: qsTr("Leave it on"), go: qsTr("Turn off"), icon: "bluetooth" }, () => set(false));
    }
    function set(to: bool): void { stop(); manager.bluetoothBlocked = !to; manager.adapters.forEach(a => a.powered = to) }
    function look(): void { looking = true; manager.adapters.forEach(a => { if (a.powered) { a.startDiscovery() } }); enough.restart() }
    function stop(): void { if (looking) { looking = false; manager.adapters.forEach(a => { if (a.discovering) { a.stopDiscovery() } }) } }
    function press(d: var): bool {
        if (busy[d.ubi]) { return false }
        const name = called(d), last = hand(d) && !manager.devices.some(o => o.address !== d.address && hand(o)), forget = () => d.adapter.removeDevice(d);
        host.choose(name, [d.connected ? { text: qsTr("Disconnect"), about: qsTr("Turn it on again to bring it back"), icon: "x", what: () => pairing.disconnect(d, drawing(d)) } : { text: qsTr("Connect"), icon: "bluetooth", what: () => pairing.connect(d, name, drawing(d)) },
            { text: qsTr("Forget it"), about: qsTr("Pair it again to use it here"), icon: "trash-2", what: () => {
                if (!last) { forget(); return }
                host.question({ title: qsTr("Forget %1?").arg(name), text: qsTr("Your controller turns off with it. You’ll need a cable or a keyboard to pair it again."), stay: qsTr("Keep it"), go: qsTr("Forget it"), icon: "trash-2" }, forget);
            } }]);
        return true;
    }
    function add(d: var): bool {
        if (busy[d.ubi]) { return false }
        pairing.add(d, called(d), drawing(d));
        return true;
    }
    Connections { target: page.pairing; function onAdded(): void { page.stop() } }
    Component.onDestruction: stop()
    Connections { target: page.host; function onActiveChanged(): void { if (!page.host.active) { page.stop() } } }       // a game is in front now, and a search costs it Wi-Fi and Bluetooth time
    Timer { interval: 3000; running: true; onTriggered: page.settled = true }
    Timer { id: enough; interval: 120000; onTriggered: page.stop() }
}
