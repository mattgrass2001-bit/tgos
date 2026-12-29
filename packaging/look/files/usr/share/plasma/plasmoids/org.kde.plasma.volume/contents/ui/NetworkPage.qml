// The networks in reach, the cable and VPNs: a press connects; one that is connected, or that needs a password, opens below its line.
import QtQuick
import QtQuick.Layouts
import org.kde.kirigami as Kirigami
import org.kde.plasma.networkmanagement as Network
import org.tgos.look

Subpage {
    id: page
    readonly property var net: panel.status.net
    readonly property string domain: "plasma_applet_org.kde.plasma.networkmanagement"
    property string opened: ""           // the line that stands open
    // The one that was pressed last, by its name: everything else about it changes once the PC has saved it
    property string asked: ""
    property string failed: ""
    property bool trying: false          // the PC has begun
    property bool leaving: false

    name: "network"
    title: net.hasWifi ? i18nd("plasmanetworkmanagement-libs", "Wi-Fi") : i18nd(domain, "Networks")
    module: "kcm_networkmanagement"
    scrolls: list
    switches: net.there && net.hasWifi
    on: net.wifiOn
    onSwitched: on => net.setWifi(on)
    onHereChanged: if (!here) { close() } else if (net.wifiOn) { net.handler.requestScan() }

    function close(): void { opened = ""; failed = "" }
    function ask(name: string, leave: bool): void {
        asked = name;
        failed = "";
        trying = false;
        leaving = leave;
        patience.restart();
        opened = "";
    }
    // what the PC says about the one that was asked for
    function heard(name: string, active: bool, idle: bool): void {
        if (name !== asked) {
            return;
        }
        if (!active && !idle) {
            trying = true;
            patience.restart();
        } else if (active ? !leaving : trying || leaving) {
            failed = idle && !leaving ? name : "";
            asked = "";
        }
    }

    Network.NetworkModel { id: known }
    Network.AppletProxyModel { id: networks; sourceModel: known }

    Connections {
        target: page.net.handler
        function onConnectionActivationFailed(path: string, message: string) { page.failed = page.asked; page.asked = "" }
    }
    // a password can be asked for in a window of its own, and that takes as long as it takes
    Timer { id: patience; interval: page.trying ? 120000 : 10000; onTriggered: { page.failed = page.trying || page.leaving ? "" : page.asked; page.asked = "" } }
    Timer { interval: 10200; repeat: true; running: page.here && page.panel.status.opened && page.net.wifiOn && page.opened === ""; onTriggered: page.net.handler.requestScan() }

    // The list must not move under somebody who is typing. What came or went meanwhile is let in when the line has closed: two movements at once would leave a gap
    onOpenedChanged: if (opened !== "") { closed.stop(); hold(true) } else { closed.restart() }
    function hold(on: bool): void { networks.setData(networks.index(0, 0), on, Network.NetworkModel.DelayModelUpdatesRole) }
    Timer { id: closed; interval: Kirigami.Units.longDuration + 60; onTriggered: { page.hold(false); list.straighten() } }

    Rows {
        id: list
        model: page.net.there ? networks : null

        delegate: Fold {
            id: network
            required property var model
            readonly property string name: model.Name            // it stays; the name with the device behind it comes and goes while a network is being saved
            readonly property bool active: model.ConnectionState === Network.Enums.Activated
            readonly property bool idle: model.ConnectionState === Network.Enums.Deactivated || model.ConnectionState === Network.Enums.UnknownState
            readonly property bool needsPassword: !model.Uuid && model.Type === Network.Enums.Wireless
                && [Network.Enums.StaticWep, Network.Enums.WpaPsk, Network.Enums.Wpa2Psk, Network.Enums.SAE].includes(model.SecurityType)
            readonly property bool typed: opened && password.text !== ""

            rows: list
            // not the access point: the strongest of several changes, and the row would close under the password that somebody is typing
            key: model.Uuid || `${name} ${model.DevicePath}`
            opened: page.opened === key
            onHeightChanged: if (opened) { page.panel.reveal(network) }
            onActiveChanged: page.heard(name, active, idle)
            onIdleChanged: page.heard(name, active, idle)
            onTypedChanged: page.panel.status.typing = typed
            Component.onDestruction: if (typed) { page.panel.status.typing = false }          // the network service went away, and the list with it

            function connect(password: string): void {
                page.ask(name, false);
                if (password !== "") {
                    page.net.handler.addAndActivateConnection(model.DevicePath, model.SpecificPath, password);
                } else if (model.Uuid) {
                    page.net.handler.activateConnection(model.ConnectionPath, model.DevicePath, model.SpecificPath);
                } else {
                    page.net.handler.addAndActivateConnection(model.DevicePath, model.SpecificPath);
                }
            }
            function disconnect(): void {
                page.ask(name, true);
                page.net.handler.deactivateConnection(model.ConnectionPath, model.DevicePath);
            }
            onOpenedChanged: {
                password.text = "";
                if (opened && needsPassword) { password.forceActiveFocus() }
            }

            line {
                iconName: model.ConnectionIcon
                text: page.asked === name || page.failed === name ? name : model.ItemUniqueName        // with two adapters the same network stands there twice
                about: page.failed === name ? page.panel.words.failed : active && page.net.cutOff ? page.panel.words.noInternet : ""
                on: active
                busy: (!active && !idle) || page.asked === name
            }
            onPressed: {
                if (opened) { page.close() }
                else if (active || needsPassword && idle) { page.failed = ""; page.opened = key }
                else if (idle) { connect("") }
                else { disconnect() }
            }

            Rectangle {
                Layout.fillWidth: true
                visible: network.needsPassword && network.idle
                implicitHeight: 36
                radius: 8
                color: Qt.alpha(Kirigami.Theme.textColor, 0.07)
                border { width: password.activeFocus ? 2 : 1; color: password.activeFocus ? Kirigami.Theme.highlightColor : Qt.alpha(Kirigami.Theme.textColor, 0.14) }
                TextInput {
                    id: password
                    property bool shown: false
                    readonly property bool fits: network.model.SecurityType === Network.Enums.StaticWep ? /^(.{5}|[0-9a-fA-F]{10}|.{13}|[0-9a-fA-F]{26})$/.test(text) : /^.{8,64}$/.test(text)
                    anchors { left: parent.left; right: eye.left; leftMargin: 10; rightMargin: 4; verticalCenter: parent.verticalCenter }
                    clip: true
                    activeFocusOnTab: true
                    echoMode: shown ? TextInput.Normal : TextInput.Password
                    inputMethodHints: Qt.ImhSensitiveData | Qt.ImhNoPredictiveText | Qt.ImhNoAutoUppercase
                    color: Kirigami.Theme.textColor
                    selectionColor: Kirigami.Theme.highlightColor
                    selectedTextColor: Kirigami.Theme.highlightedTextColor
                    selectByMouse: true
                    font: Kirigami.Theme.defaultFont
                    Accessible.name: i18nd("libplasma6", "Password")
                    onAccepted: if (fits) { network.connect(text) }
                    Text { anchors.fill: parent; visible: password.text === "" && password.preeditText === ""; text: i18nd("libplasma6", "Password"); color: Kirigami.Theme.disabledTextColor; font: password.font; verticalAlignment: Text.AlignVCenter; elide: Text.ElideRight }
                }
                Push {
                    id: eye
                    anchors { right: parent.right; rightMargin: 2; verticalCenter: parent.verticalCenter }
                    implicitHeight: 32
                    iconSize: 16
                    text: i18nd("libplasma6", "Password")
                    iconName: password.shown ? "password-show-off" : "password-show-on"
                    open: password.shown
                    onClicked: password.shown = !password.shown
                }
            }
            Item { Layout.fillWidth: true; visible: !(network.needsPassword && network.idle) }
            Push {
                text: network.idle ? i18nd(page.domain, "Connect") : i18nd(page.domain, "Disconnect")
                filled: network.idle
                framed: true
                enabled: !network.idle || !network.needsPassword || password.fits
                onClicked: network.idle ? network.connect(password.text) : network.disconnect()
            }
        }
    }
    Bar { view: list }

    Nothing {
        visible: list.count === 0
        waiting: page.net.there && (page.turning && page.wanted || early.running && page.net.wifiOn)
        iconName: page.net.airplane ? "network-flightmode-on" : page.net.hasWifi && !page.net.wifiOn ? "network-wireless-off" : "network-wired-disconnected"
        text: page.net.trouble || (page.net.hasWifi && !page.net.wifiOn ? i18nd("plasmanetworkmanagement-libs", "Wi-Fi") + " · " + page.panel.words.off : page.net.notConnected)
    }
    Timer { id: early; interval: 4000; running: true }

    foot: Line {
        id: hotspot
        property bool asked: false
        Layout.fillWidth: true
        visible: page.net.there && (page.net.handler.hotspotSupported || on)
        iconName: "network-wireless-hotspot"
        text: i18nd(page.domain, "Hotspot")
        switches: true
        on: page.net.handler.hotspotActive
        busy: asked
        onOnChanged: asked = false
        onClicked: {
            asked = true;
            on ? page.net.handler.stopHotspot() : page.net.handler.createHotspot();
        }
    }
    Timer { running: hotspot.asked; interval: 10000; onTriggered: hotspot.asked = false }
}
