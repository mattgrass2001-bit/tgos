// The paired devices: a press connects one, and opens the line of one that is connected.
import QtQuick
import QtQuick.Layouts
import org.kde.bluezqt as BluezQt
import org.kde.plasma.private.bluetooth as Bluetooth
import org.tgos.look

Subpage {
    id: page
    readonly property string domain: "plasma_applet_org.kde.plasma.bluetooth"
    property string opened: ""
    property bool asking: false

    name: "bluetooth"
    title: i18nd(domain, "Bluetooth")
    module: "kcm_bluetooth"
    scrolls: list
    switches: true
    on: BluezQt.Manager.bluetoothOperational
    // on a PC with nothing but a Bluetooth mouse and keyboard, nobody could turn it on again
    before: on => {
        asking = !on && BluezQt.Manager.connectedDevices.some(device => /^input-(mouse|keyboard|tablet)/.test(device.icon));
        if (asking) {
            keep.forceActiveFocus(Qt.TabFocusReason);
        }
        return !asking;
    }
    onSwitched: on => {
        BluezQt.Manager.bluetoothBlocked = !on;
        BluezQt.Manager.adapters.forEach(adapter => adapter.powered = on);
    }
    onOnChanged: asking = false
    onHereChanged: if (!here) { opened = ""; asking = false }

    Bluetooth.DevicesProxyModel { id: devices; hideBlockedDevices: true; Component.onCompleted: sourceModel = Bluetooth.SharedDevicesStateProxyModel }

    Rows {
        id: list
        visible: !page.asking
        model: page.on ? devices : null
        delegate: Fold {
            id: device
            required property var model
            readonly property bool moving: model.Connecting || model.Disconnecting
            readonly property bool active: model.Connected
            rows: list
            key: model.Ubi
            opened: page.opened === key
            onActiveChanged: if (opened) { page.opened = "" }
            line {
                iconName: model.Icon || "network-bluetooth"
                text: model.DeviceFullName || model.Name
                ends: true
                about: model.ConnectionFailed && !moving ? page.panel.words.failed : model.Connecting ? page.panel.words.connecting : ""
                value: model.Connected && model.Battery ? model.Battery.percentage + "%" : ""
                on: active
                busy: moving
            }
            onPressed: {
                if (moving) {
                    return;
                }
                if (active) {
                    page.opened = opened ? "" : key;
                } else {
                    page.opened = "";
                    Bluetooth.SharedDevicesStateProxyModel.registerConnectingCallForDeviceUbi(model.Device.connectToDevice(), key);
                }
            }

            Item { Layout.fillWidth: true }
            Push {
                text: i18nd("plasma_applet_org.kde.plasma.networkmanagement", "Disconnect")
                framed: true
                onClicked: { page.opened = ""; Bluetooth.SharedDevicesStateProxyModel.registerDisconnectingCallForDeviceUbi(device.model.Device.disconnectFromDevice(), device.key) }
            }
        }
    }
    Bar { view: list }

    Nothing {
        visible: list.count === 0 && !page.asking
        waiting: page.turning && page.wanted
        iconName: page.on ? "network-bluetooth-symbolic" : "network-bluetooth-inactive-symbolic"
        text: page.on ? Say.it(i18nd(page.domain, "No devices paired")) : page.title + " · " + page.panel.words.off
    }
    Nothing {
        visible: page.asking
        iconName: "network-bluetooth-inactive-symbolic"
        text: page.panel.words.stops
        Push { id: keep; text: i18ndc("plasma_shell_org.kde.plasma.desktop", "@action:button", "Cancel"); framed: true; onClicked: page.asking = false }
        Push { text: page.panel.words.turnOff; filled: true; onClicked: { page.asking = false; page.turn(false) } }
    }

    foot: Line {
        Layout.fillWidth: true
        enabled: page.on
        iconName: "list-add"
        text: Say.it(i18ndc(page.domain, "@action:button", "Pair Device…"))
        onClicked: { Bluetooth.LaunchApp.launchWizard(); page.panel.close() }
    }
}
