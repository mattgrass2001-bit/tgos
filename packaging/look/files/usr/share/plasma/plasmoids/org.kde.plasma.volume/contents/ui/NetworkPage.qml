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
    property string asked: ""            // the one that was pressed last, until the PC reports something about it
    property string failed: ""

    name: "network"
    title: net.hasWifi ? i18nd("plasmanetworkmanagement-libs", "Wi-Fi") : i18nd(domain, "Networks")
    module: "kcm_networkmanagement"
    switches: net.hasWifi
    on: net.wifiOn
    onSwitched: on => net.setWifi(on)
    onHereChanged: if (!here) { close() } else if (net.wifiOn) { net.handler.requestScan() }

    function close(): void { opened = ""; failed = "" }

    Network.NetworkModel { id: known }
    Network.AppletProxyModel { id: networks; sourceModel: known }

    Connections {
        target: page.net.handler
        function onConnectionActivationFailed(path: string, message: string) { page.failed = page.asked; page.asked = "" }
    }
    Timer { id: patience; interval: 10000; onTriggered: page.asked = "" }
    Timer { interval: 10200; repeat: true; running: page.here && page.panel.status.opened && page.net.wifiOn && page.opened === ""; onTriggered: page.net.handler.requestScan() }

    Rows {
        id: list
        model: networks

        delegate: Item {
            id: network
            required property var model
            required property int index
            readonly property string key: model.Uuid || model.SpecificPath || model.ItemUniqueName
            readonly property bool marked: line.activeFocus
            onMarkedChanged: if (marked) { list.hold(this) }
            onKeyChanged: list.moved(this)
            function take(): void { line.forceActiveFocus(Qt.TabFocusReason) }
            readonly property bool active: model.ConnectionState === Network.Enums.Activated
            readonly property bool idle: model.ConnectionState === Network.Enums.Deactivated || model.ConnectionState === Network.Enums.UnknownState
            readonly property bool busy: (!active && !idle) || page.asked === key
            readonly property bool needsPassword: !model.Uuid && model.Type === Network.Enums.Wireless
                && [Network.Enums.StaticWep, Network.Enums.WpaPsk, Network.Enums.Wpa2Psk, Network.Enums.SAE].includes(model.SecurityType)
            readonly property bool opened: page.opened === key

            width: list.across
            height: line.implicitHeight + (opened ? below.implicitHeight + 8 : 0)
            clip: true
            onHeightChanged: if (opened) { page.panel.reveal(network) }
            Behavior on height { NumberAnimation { duration: Kirigami.Units.longDuration; easing.type: Easing.OutCubic } }

            function connect(password: string): void {
                page.asked = key;
                page.failed = "";
                patience.restart();
                if (password !== "") {
                    page.net.handler.addAndActivateConnection(model.DevicePath, model.SpecificPath, password);
                } else if (model.Uuid) {
                    page.net.handler.activateConnection(model.ConnectionPath, model.DevicePath, model.SpecificPath);
                } else {
                    page.net.handler.addAndActivateConnection(model.DevicePath, model.SpecificPath);
                }
                page.opened = "";
            }
            function disconnect(): void {
                page.asked = key;
                patience.restart();
                page.net.handler.deactivateConnection(model.ConnectionPath, model.DevicePath);
                page.opened = "";
            }
            onActiveChanged: if (page.asked === key) { page.asked = "" }
            // the list must not move under somebody who is typing
            onOpenedChanged: {
                list.calm();
                networks.setData(networks.index(index, 0), opened, Network.NetworkModel.DelayModelUpdatesRole);
                password.text = "";
                if (opened && needsPassword) { password.forceActiveFocus() }
            }

            Line {
                id: line
                width: parent.width
                iconName: network.model.ConnectionIcon
                text: network.model.ItemUniqueName
                about: page.failed === network.key ? page.panel.words.failed : ""
                chooses: true
                on: network.active
                busy: network.busy
                open: network.opened
                onClicked: {
                    if (network.opened) { page.close() }
                    else if (network.active || network.needsPassword) { page.failed = ""; page.opened = network.key }
                    else if (network.idle) { network.connect("") }
                    else { network.disconnect() }
                }
            }

            RowLayout {
                id: below
                anchors { left: parent.left; right: parent.right; top: line.bottom; topMargin: 4; leftMargin: 44; rightMargin: 4 }
                visible: network.opened
                spacing: 6

                Rectangle {
                    Layout.fillWidth: true
                    visible: network.needsPassword && network.idle
                    implicitHeight: 36
                    radius: 9
                    color: Qt.alpha(Kirigami.Theme.textColor, 0.07)
                    border { width: 1; color: password.activeFocus ? Kirigami.Theme.highlightColor : Qt.alpha(Kirigami.Theme.textColor, 0.14) }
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
                        iconSize: 18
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
    }
    Bar { view: list }

    Nothing {
        visible: list.count === 0
        waiting: page.turning && page.wanted || early.running && page.net.wifiOn
        iconName: page.net.hasWifi && !page.net.wifiOn ? "network-wireless-off" : "network-wired-disconnected"
        text: page.net.hasWifi && !page.net.wifiOn ? i18nd("plasmanetworkmanagement-libs", "Wi-Fi") + " · " + page.panel.words.off : page.net.notConnected
    }
    Timer { id: early; interval: 4000; running: true }
}
