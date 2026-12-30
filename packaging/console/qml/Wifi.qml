// The networks in reach, from KDE's own part for them, and the attempts to join one (Joining.qml). The page shows it (NetworkPage.qml); it stays until they are over, also when the page is left.
import QtQuick
import org.kde.plasma.networkmanagement as Network

Item {
    id: wifi
    property var host
    property bool shown: false           // the page is there
    readonly property bool there: devices.wirelessDeviceAvailable
    readonly property bool on: enabled_.wirelessEnabled && enabled_.wirelessHwEnabled
    readonly property bool pending: air.pending || wire.pending
    property alias handler: handler
    property var all: []                 // the networks in reach, as they are once KDE's list has settled. While it is sorted anew, its lines change one word after the other, and for a moment say what isn't so

    property bool over: false            // the page is gone. What was put off until later can still come then
    Component.onDestruction: over = true

    function take(): void {
        if (over) { return }
        const found = [];
        for (let i = 0; i < list.count; i++) { const n = list.itemAt(i); if (n && n.index >= 0) { found.push(n.now) } }
        const sockets = found.filter(n => n.cable).map(n => n.place).filter((p, i, places) => places.indexOf(p) === i).sort();
        all = found.map(n => n.cable && sockets.length > 1 ? Object.assign({}, n, { name: qsTr("Cable %1").arg(sockets.indexOf(n.place) + 1) }) : n);
        air.look();
        wire.look();
    }
    Component.onCompleted: take()
    // Every network that the PC has saved, also the ones that are out of reach
    function saved(): var {
        const found = [];
        for (let i = 0; i < kept.count; i++) { const m = kept.itemAt(i)?.model; if (m?.Uuid) { found.push({ uuid: m.Uuid, path: m.ConnectionPath, ssid: m.Ssid, active: m.ConnectionState === Network.Enums.Activated }) } }
        return found;
    }
    function find(key: string): var { return all.find(n => n.key === key) ?? null }
    function turn(to: bool): void { handler.enableWireless(to) }
    onOnChanged: if (!on) { air.drop() }                 // here or anywhere else: nobody waits for a network anymore
    function connect(net: var, password: string): void { net.joining.start(net, password) }
    function leave(net: var): void {
        if (net.joining.asked === net.key) { const whole = !!net.joining.fresh; net.joining.drop(); if (whole) { return } }      // a new one goes altogether, and the PC looks for one it knows
        handler.deactivateConnection(net.model.ConnectionPath, net.model.DevicePath);
    }
    function forget(net: var): void { if (net.failed) { net.joining.failed = "" } handler.removeConnection(net.model.ConnectionPath) }

    Joining { id: air; from: wifi }
    Joining { id: wire; from: wifi }
    Network.Handler { id: handler; onConnectionActivationFailed: path => { const n = wifi.all.find(n => n.model.ConnectionPath === path); if (n) { n.joining.refused(n) } } }
    Network.EnabledConnections { id: enabled_ }
    Network.AvailableDevices { id: devices }
    Network.NetworkModel { id: known }
    Network.AppletProxyModel { id: networks; sourceModel: known }
    // Looking around takes the radio away from its channel for a moment, so never while a game is in front
    Timer { interval: 10200; repeat: true; triggeredOnStart: true; running: wifi.on && wifi.shown && !!wifi.host?.active; onTriggered: handler.requestScan() }
    Repeater { id: kept; model: known; Item { required property var model } }
    Repeater {
        id: list
        model: networks
        onItemRemoved: Qt.callLater(wifi.take)
        Item {
            id: net
            required property var model
            required property int index
            readonly property bool cable: model.Type === Network.Enums.Wired
            readonly property bool wireless: model.Type === Network.Enums.Wireless
            // its own name and the device that hears it: these stay when it gets saved, and when another of its access points becomes the stronger one
            readonly property string key: wireless ? "wifi " + model.DeviceName + " " + model.Ssid : "cable " + model.DeviceName + " " + (model.Uuid || model.ItemUniqueName)      // two sockets can share one saved network
            readonly property string place: cable ? "cable " + model.DeviceName : key       // what gets one line: a socket can have several saved networks, the one that was used last comes first
            readonly property string name: cable ? qsTr("Cable") : (model.Ssid || model.ItemUniqueName).replace(/[\u0000-\u001f\u007f-\u009f\u200b-\u200f\u2028-\u202e\u2060-\u206f\ufeff]+/g, " ").trim()
            readonly property var joining: cable ? wire : air
            readonly property bool active: model.ConnectionState === Network.Enums.Activated
            readonly property bool ending: model.ConnectionState === Network.Enums.Deactivating
            readonly property bool busy: joining.asked === key || ending || model.ConnectionState === Network.Enums.Activating && !failed       // after a wrong password the PC goes on for minutes
            readonly property bool failed: joining.failed === key
            readonly property bool saved: !!model.Uuid
            readonly property bool free: wireless && (model.SecurityType === Network.Enums.NoneSecurity || !saved && model.SecurityType === Network.Enums.UnknownSecurity)       // KDE has no name for an open one that isn't saved
            readonly property bool old: model.SecurityType === Network.Enums.StaticWep
            readonly property bool secret: [Network.Enums.StaticWep, Network.Enums.WpaPsk, Network.Enums.Wpa2Psk, Network.Enums.SAE].includes(model.SecurityType)        // one password opens it
            readonly property bool locked: !saved && secret
            readonly property bool company: [Network.Enums.DynamicWep, Network.Enums.Leap, Network.Enums.WpaEap, Network.Enums.Wpa2Eap, Network.Enums.Wpa3SuiteB192].includes(model.SecurityType)      // a name and a password open it
            readonly property string drawing: cable ? "ethernet-port" : model.Signal > 66 ? "wifi" : model.Signal > 33 ? "wifi-high" : "wifi-low"
            readonly property var now: ({ index, key, place, name, cable, wireless, joining, active, ending, busy, failed, fresh: joining.fresh?.key === key, saved, free, old, secret, locked, company, drawing,
                model: { Uuid: model.Uuid, ConnectionPath: model.ConnectionPath, DevicePath: model.DevicePath, SpecificPath: model.SpecificPath, Ssid: model.Ssid } })
            onNowChanged: Qt.callLater(wifi.take)
        }
    }
}
