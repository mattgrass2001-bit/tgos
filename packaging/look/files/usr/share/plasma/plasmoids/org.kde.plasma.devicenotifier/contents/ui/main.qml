// What was plugged in: sticks, disks, cards, discs and phones. KDE's program behind this item watches them, opens them and makes them safe to unplug; the list and its
// lines are here. The folder has the name of KDE's item and stands before it: a version without the look has KDE's list again, with the same settings.
import QtQuick
import org.kde.config as Config
import org.kde.kcmutils as Settings
import org.kde.kirigami as Kirigami
import org.kde.plasma.core as PlasmaCore
import org.kde.plasma.plasmoid
import plasma.applet.org.kde.plasma.devicenotifier as Kde

PlasmoidItem {
    id: root

    readonly property var chosen: Plasmoid.configuration
    readonly property alias devices: devices
    readonly property real letters: Math.max(1, Kirigami.Theme.defaultFont.pointSize / 10)        // everything grows with them
    readonly property int room: Screen.height > 0 ? Screen.height - 90 : 600        // what the bar leaves; asked here, because the panel is on no screen yet when it is made
    readonly property bool inBar: Plasmoid.formFactor === PlasmaCore.Types.Horizontal || Plasmoid.formFactor === PlasmaCore.Types.Vertical
    readonly property string nothing: chosen.removableDevices ? i18nd("plasma_applet_org.kde.plasma.devicenotifier", "No removable devices attached") : i18nd("plasma_applet_org.kde.plasma.devicenotifier", "No disks available")

    // for a moment the sign in the bar says how it went
    property string outcome
    function tell(well: bool): void { outcome = well ? "dialog-ok" : "dialog-error"; told.restart() }
    Timer { id: told; interval: 5000; onTriggered: root.outcome = "" }

    Kde.DeviceFilterControl {
        id: devices
        filterType: root.chosen.allDevices ? Kde.DeviceFilterControl.All : root.chosen.removableDevices ? Kde.DeviceFilterControl.Removable : Kde.DeviceFilterControl.Unremovable
        isVisible: root.expanded || came.visible             // then it asks how full they are
        onLastUdiChanged: if (lastDeviceAdded && root.chosen.popupOnNewDevice && !starting.running) {
            dismissUsbDeviceAddedNotification();             // the system's own notice says less
            if (!root.expanded) { came.add(lastUdi) }
        }
    }
    // what is there when somebody signs in was not plugged in just now
    Timer { id: starting; interval: 3000; running: true }

    Came { id: came; owner: root }
    onExpandedChanged: open => { if (open) { came.leave() } }

    toolTipMainText: devices.lastUdi !== "" ? i18nd("plasma_applet_org.kde.plasma.devicenotifier", "Most Recent Device") : i18nd("plasma_applet_org.kde.plasma.devicenotifier", "No Devices Available")
    toolTipSubText: devices.lastUdi !== "" ? devices.lastDescription : ""
    toolTipTextFormat: Text.PlainText
    switchWidth: Kirigami.Units.gridUnit * 10
    switchHeight: Kirigami.Units.gridUnit * 10
    Plasmoid.icon: {
        const name = outcome || (devices.lastUdi !== "" && devices.lastIcon !== "kdeconnect" ? devices.lastIcon : "device-notifier");
        return inBar && !name.endsWith("-symbolic") ? name + "-symbolic" : name;
    }
    Plasmoid.status: devices.deviceCount > 0 || outcome !== "" ? PlasmaCore.Types.ActiveStatus : PlasmaCore.Types.PassiveStatus

    fullRepresentation: Drives { owner: root }

    PlasmaCore.Action {
        id: configure
        text: i18ndc("plasma_applet_org.kde.plasma.devicenotifier", "Open auto mounter kcm", "Configure Removable Devices…")
        icon.name: "configure"
        visible: Config.KAuthorized.authorizeControlModule("device_automounter_kcm")
        onTriggered: Settings.KCMLauncher.openSystemSettings("kcm_device_automounter")
    }
    Component.onCompleted: Plasmoid.setInternalAction("configure", configure)

    component Kind: PlasmaCore.Action {
        required property string key
        checkable: true
        checked: root.chosen[key]
        actionGroup: kinds
        onTriggered: checked => { if (checked) { ["removableDevices", "nonRemovableDevices", "allDevices"].forEach(k => root.chosen[k] = k === key) } }
    }
    PlasmaCore.ActionGroup { id: kinds }
    Plasmoid.contextualActions: [
        // the tray draws the important ones as buttons beside the title. For a single device its line has the button already
        PlasmaCore.Action {
            text: i18nd("plasma_applet_org.kde.plasma.devicenotifier", "Remove All")
            icon.name: "media-eject-symbolic"
            priority: PlasmaCore.Action.HighPriority
            visible: devices.unmountableCount > 1
            onTriggered: devices.unmountAllRemovables()
        },
        PlasmaCore.Action {
            text: i18nd("plasma_applet_org.kde.plasma.devicenotifier", "Remove All")
            icon.name: "media-eject-symbolic"
            priority: PlasmaCore.Action.LowPriority
            visible: devices.unmountableCount === 1
            onTriggered: devices.unmountAllRemovables()
        },
        PlasmaCore.Action { isSeparator: true },
        Kind { key: "removableDevices"; text: i18nd("plasma_applet_org.kde.plasma.devicenotifier", "Removable Devices"); icon.name: "drive-removable-media" },
        Kind { key: "nonRemovableDevices"; text: i18nd("plasma_applet_org.kde.plasma.devicenotifier", "Non Removable Devices"); icon.name: "drive-harddisk" },
        Kind { key: "allDevices"; text: i18nd("plasma_applet_org.kde.plasma.devicenotifier", "All Devices") },
        PlasmaCore.Action { isSeparator: true },
        PlasmaCore.Action {
            text: i18nd("plasma_applet_org.kde.plasma.devicenotifier", "Show popup when new device is plugged in")
            checkable: true
            checked: root.chosen.popupOnNewDevice
            onTriggered: checked => root.chosen.popupOnNewDevice = checked
        },
        PlasmaCore.Action { isSeparator: true }
    ]
}
