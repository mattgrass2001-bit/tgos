// The networks in reach, from KDE's own part for them, and one attempt to join one. The page shows it (NetworkPage.qml); it stays until the attempt is over, also when the page is left.
import QtQuick
import org.kde.plasma.networkmanagement as Network

Item {
    id: wifi
    property var host
    property bool shown: false           // the page is there
    readonly property bool there: devices.wirelessDeviceAvailable
    readonly property bool on: enabled_.wirelessEnabled && enabled_.wirelessHwEnabled
    property string asked                // the network that was pressed last, until the PC says something about it
    property string failed
    property var fresh: null             // a network that was given a password just now: {key, before: the saved networks that were there}
    readonly property bool pending: asked !== "" || !!fresh
    readonly property var all: { const found = []; for (let i = 0; i < list.count; i++) { const n = list.itemAt(i); if (n && n.index >= 0) { found.push(n) } } return found }

    function turn(to: bool): void { handler.enableWireless(to) }
    function leave(net: var): void { handler.deactivateConnection(net.model.ConnectionPath, net.model.DevicePath) }
    function forget(net: var): void { handler.removeConnection(net.model.ConnectionPath) }
    function find(key: string): var { return all.find(n => n.key === key) ?? null }
    function connect(net: var, password: string): void {
        asked = net.key;
        failed = "";
        if (password) { fresh = { key: net.key, before: all.map(n => n.model.Uuid) }; handler.addAndActivateConnection(net.model.DevicePath, net.model.SpecificPath, password) }
        else if (net.model.Uuid) { handler.activateConnection(net.model.ConnectionPath, net.model.DevicePath, net.model.SpecificPath) }
        else { handler.addAndActivateConnection(net.model.DevicePath, net.model.SpecificPath) }
        patience.restart();
    }
    // A wrong password: the PC would ask for it again in a window that needs a keyboard, and would keep a network that never worked
    function undo(): void {
        for (const n of all) { if (n.key === fresh.key && !n.active && n.model.Uuid && !fresh.before.includes(n.model.Uuid)) { handler.removeConnection(n.model.ConnectionPath) } }
        fresh = null;
    }
    function gaveUp(): void {
        failed = asked;
        asked = "";
        host.say(fresh ? qsTr("Couldn’t connect. Check the password.") : qsTr("Couldn’t connect."), "wifi-off");
        if (fresh) { undo() }
    }
    function joined(net: var): void {
        if (asked !== net.key && fresh?.key !== net.key) { return }
        asked = failed = "";
        fresh = null;
        host.say(qsTr("Connected to %1").arg(net.name), "wifi");
    }

    Network.Handler { id: handler; onConnectionActivationFailed: if (wifi.asked) { wifi.gaveUp() } }
    Network.EnabledConnections { id: enabled_ }
    Network.AvailableDevices { id: devices }
    Network.NetworkModel { id: known }
    Network.AppletProxyModel { id: networks; sourceModel: known }
    // Looking around takes the radio away from its channel for a moment, so never while a game is in front
    Timer { interval: 10200; repeat: true; triggeredOnStart: true; running: wifi.on && wifi.shown && !!wifi.host?.active; onTriggered: handler.requestScan() }
    Timer { id: patience; interval: 25000; onTriggered: if (wifi.asked) { wifi.gaveUp() } }
    Repeater {
        id: list
        model: networks
        Item {
            id: net
            required property var model
            required property int index
            readonly property bool cable: model.Type === Network.Enums.Wired
            readonly property bool wireless: model.Type === Network.Enums.Wireless
            // its own name and the device that hears it: these stay when it gets saved, and when another of its access points becomes the stronger one
            readonly property string key: wireless ? "wifi " + model.DeviceName + " " + model.Ssid : model.Uuid || model.ItemUniqueName
            readonly property string name: cable ? qsTr("Cable") : (model.Ssid || model.ItemUniqueName).replace(/[\u0000-\u001f\u007f-\u009f\u200b-\u200f\u2028-\u202e\u2060-\u206f\ufeff]+/g, " ").trim()
            readonly property bool active: model.ConnectionState === Network.Enums.Activated
            readonly property bool busy: wifi.asked === key || [Network.Enums.Activating, Network.Enums.Deactivating].includes(model.ConnectionState)
            readonly property bool saved: !!model.Uuid
            readonly property bool free: wireless && (model.SecurityType === Network.Enums.NoneSecurity || !saved && model.SecurityType === Network.Enums.UnknownSecurity)       // KDE has no name for an open one that isn't saved
            readonly property bool old: model.SecurityType === Network.Enums.StaticWep
            readonly property bool locked: !saved && [Network.Enums.StaticWep, Network.Enums.WpaPsk, Network.Enums.Wpa2Psk, Network.Enums.SAE].includes(model.SecurityType)
            readonly property bool company: !saved && [Network.Enums.DynamicWep, Network.Enums.Leap, Network.Enums.WpaEap, Network.Enums.Wpa2Eap, Network.Enums.Wpa3SuiteB192].includes(model.SecurityType)
            readonly property string drawing: cable ? "ethernet-port" : model.Signal > 66 ? "wifi" : model.Signal > 33 ? "wifi-high" : "wifi-low"
            onActiveChanged: if (active) { wifi.joined(net) }
        }
    }
}
