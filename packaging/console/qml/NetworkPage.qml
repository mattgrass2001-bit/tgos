// The networks in reach and the cable, from KDE's own part for them: passwords and saved networks are the same as on the desktop.
import QtQuick
import org.kde.plasma.networkmanagement as Network

Page {
    id: page
    wait: !settled && list.count === 0 && wifi && on
    readonly property bool wifi: devices.wirelessDeviceAvailable
    readonly property bool on: enabled_.wirelessEnabled && enabled_.wirelessHwEnabled
    note: list.count > 0 || wait ? "" : !wifi ? qsTr("Plug in a network cable.") : !on ? "" : qsTr("No networks in reach.")
    property string asked                // the network that was pressed last, until the PC says something about it
    property string failed
    property var fresh: null             // a network that was given a password just now: {name, at, path, device}
    property bool settled: false
    rows: {
        const out = wifi ? [{ key: "wifi", text: qsTr("Wi-Fi"), icon: on ? "wifi" : "wifi-off", toggled: on ? 1 : 0, act: () => handler.enableWireless(!on) }] : [];
        const nets = [];
        for (let i = 0; i < list.count; i++) { const n = list.itemAt(i); if (n && n.index >= 0 && n.shown) { nets.push(n) } }
        return out.concat(nets.sort((a, b) => a.index - b.index).map(n => n.row));
    }

    function closing(): void { if (fresh) { undo() } }
    function connect(net: var, password: string): void {
        asked = net.key;
        failed = "";
        if (password) { fresh = { name: net.name, net: net.key }; handler.addAndActivateConnection(net.model.DevicePath, net.model.SpecificPath, password) }
        else if (net.model.Uuid) { handler.activateConnection(net.model.ConnectionPath, net.model.DevicePath, net.model.SpecificPath) }
        else { handler.addAndActivateConnection(net.model.DevicePath, net.model.SpecificPath) }
        patience.restart();
    }
    function press(net: var): void {
        if (net.active) {
            const path = net.model.ConnectionPath, device = net.model.DevicePath;
            const options = [{ text: qsTr("Disconnect"), icon: "wifi-off", what: () => handler.deactivateConnection(path, device) }];
            if (!net.cable) { options.push({ text: qsTr("Forget this network"), icon: "trash-2", what: () => handler.removeConnection(path) }) }
            host.choose(net.name, options);
        } else if (net.busy) {
            handler.deactivateConnection(net.model.ConnectionPath, net.model.DevicePath);
        } else if (net.company) {
            host.say(qsTr("Set this one up on the desktop first."), "monitor");
        } else if (net.locked) {
            const key = net.key;
            host.type({ title: qsTr("Password for %1").arg(net.name), secret: true, least: net.old ? 5 : 8, most: 64 }, text => { const n = find(key); if (n) { connect(n, text) } else { host.say(qsTr("That network is gone."), "wifi-off") } });
        } else { connect(net, "") }
    }
    function find(key: string): var { for (let i = 0; i < list.count; i++) { if (list.itemAt(i)?.key === key) { return list.itemAt(i) } } return null }
    // A wrong password: the PC would ask for it again in a window that needs a keyboard, and would keep a network that never worked
    function undo(): void {
        const net = find(fresh.net) ?? find(fresh.uuid ?? "");
        if (net && !net.active && net.model.Uuid) { handler.removeConnection(net.model.ConnectionPath) }
        fresh = null;
    }
    function gaveUp(): void {
        failed = asked;
        asked = "";
        if (fresh) { host.say(qsTr("Couldn’t connect. Check the password."), "wifi-off"); undo() }
        else { host.say(qsTr("Couldn’t connect."), "wifi-off") }
    }

    Network.Handler { id: handler; onConnectionActivationFailed: if (page.asked) { page.gaveUp() } }
    Network.EnabledConnections { id: enabled_ }
    Network.AvailableDevices { id: devices }
    Network.NetworkModel { id: known }
    Network.AppletProxyModel { id: networks; sourceModel: known }
    Component.onCompleted: if (on) { handler.requestScan() }
    Timer { interval: 4000; running: true; onTriggered: page.settled = true }
    Timer { interval: 10200; repeat: true; running: page.on; onTriggered: handler.requestScan() }
    Timer { id: patience; interval: 25000; onTriggered: if (page.asked) { page.gaveUp() } }
    Repeater {
        id: list
        model: networks
        Item {
            id: net
            required property var model
            required property int index
            readonly property string key: model.SpecificPath || model.Uuid || model.ItemUniqueName
            readonly property string name: cable ? qsTr("Cable") : model.ItemUniqueName
            readonly property bool cable: model.Type === Network.Enums.Wired
            readonly property bool shown: cable ? active || busy : model.Type === Network.Enums.Wireless && model.ItemUniqueName !== ""
            readonly property bool active: model.ConnectionState === Network.Enums.Activated
            readonly property bool busy: page.asked === key || [Network.Enums.Activating, Network.Enums.Deactivating].includes(model.ConnectionState)
            readonly property bool old: model.SecurityType === Network.Enums.StaticWep
            readonly property bool locked: !model.Uuid && [Network.Enums.StaticWep, Network.Enums.WpaPsk, Network.Enums.Wpa2Psk, Network.Enums.SAE].includes(model.SecurityType)
            readonly property bool company: !model.Uuid && [Network.Enums.DynamicWep, Network.Enums.Leap, Network.Enums.WpaEap, Network.Enums.Wpa2Eap, Network.Enums.Wpa3SuiteB192].includes(model.SecurityType)
            readonly property string drawing: cable ? "ethernet-port" : model.Signal > 66 ? "wifi" : model.Signal > 33 ? "wifi-high" : "wifi-low"
            readonly property var row: ({ key: key, text: name, icon: drawing, value: busy ? qsTr("Connecting…") : page.failed === key ? qsTr("Couldn’t connect") : model.SecurityType === Network.Enums.NoneSecurity && !cable && !active ? qsTr("No password") : "",
                marked: active, busy: busy, act: () => page.press(net) })
            onActiveChanged: if (active && (page.asked === key || page.fresh?.name === name)) { page.asked = ""; page.failed = ""; page.fresh = null; page.host.say(qsTr("Connected to %1").arg(name), "wifi") }
        }
    }
}
