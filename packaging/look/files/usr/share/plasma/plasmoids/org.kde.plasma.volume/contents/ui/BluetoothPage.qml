import QtQuick
import QtQuick.Layouts
import org.kde.bluezqt as BluezQt
import org.kde.plasma.private.bluetooth as Bluetooth
import org.tgos.look

Subpage {
    id: page
    readonly property string domain: "plasma_applet_org.kde.plasma.bluetooth"

    name: "bluetooth"
    title: i18nd(domain, "Bluetooth")
    module: "kcm_bluetooth"
    switches: true
    on: BluezQt.Manager.bluetoothOperational
    onSwitched: on => {
        BluezQt.Manager.bluetoothBlocked = !on;
        BluezQt.Manager.adapters.forEach(adapter => adapter.powered = on);
    }

    Bluetooth.DevicesProxyModel { id: devices; hideBlockedDevices: true; Component.onCompleted: sourceModel = Bluetooth.SharedDevicesStateProxyModel }

    Rows {
        id: list
        model: page.on ? devices : null
        delegate: Line {
            required property var model
            readonly property string key: model.Ubi
            readonly property bool marked: activeFocus
            onMarkedChanged: if (marked) { list.hold(this) }
            onKeyChanged: list.moved(this)
            function take(): void { forceActiveFocus(Qt.TabFocusReason) }
            readonly property bool moving: model.Connecting || model.Disconnecting
            width: list.across
            iconName: model.Icon || "network-bluetooth"
            text: model.DeviceFullName || model.Name
            about: model.ConnectionFailed && !moving ? page.panel.words.failed : model.Connecting ? page.panel.words.connecting : ""
            value: model.Connected && model.Battery ? model.Battery.percentage + "%" : ""
            chooses: true
            on: model.Connected
            busy: moving
            onClicked: {
                if (moving) {
                    return;
                }
                const shared = Bluetooth.SharedDevicesStateProxyModel;
                if (model.Connected) {
                    shared.registerDisconnectingCallForDeviceUbi(model.Device.disconnectFromDevice(), model.Ubi);
                } else {
                    shared.registerConnectingCallForDeviceUbi(model.Device.connectToDevice(), model.Ubi);
                }
            }
        }
    }
    Bar { view: list }

    Nothing {
        visible: list.count === 0
        waiting: page.turning && page.wanted
        iconName: page.on ? "network-bluetooth-symbolic" : "network-bluetooth-inactive-symbolic"
        text: page.on ? i18nd(page.domain, "No devices paired") : page.title + " · " + page.panel.words.off
    }

    foot: Line {
        Layout.fillWidth: true
        enabled: page.on
        iconName: "list-add"
        text: i18ndc(page.domain, "@action:button", "Pair Device…")
        onClicked: { Bluetooth.LaunchApp.launchWizard(); page.panel.close() }
    }
}
