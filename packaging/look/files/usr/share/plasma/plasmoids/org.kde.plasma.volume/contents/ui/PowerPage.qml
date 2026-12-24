import QtQuick
import QtQuick.Layouts
import org.kde.coreaddons as KCoreAddons
import org.kde.kirigami as Kirigami
import org.kde.plasma.private.battery as Battery
import org.tgos.look

Subpage {
    id: page
    required property var power
    readonly property var battery: panel.status.battery
    property string asked: ""

    name: "power"
    title: battery.hasBatteries ? i18nd("plasma_engine_soliddevice", "Battery") : panel.words.powerMode
    module: "kcm_powerdevilprofilesconfig"

    Connections { target: page.power; function onActiveProfileChanged() { page.asked = "" } function onProfileErrorChanged() { page.asked = "" } }
    Timer { running: page.asked !== ""; interval: 6000; onTriggered: page.asked = "" }

    ColumnLayout {
        width: parent.width
        spacing: 2

        Line {
            Layout.fillWidth: true
            visible: page.battery.hasBatteries
            enabled: true
            hoverEnabled: false
            focusPolicy: Qt.NoFocus
            iconName: page.battery.icon + "-symbolic"
            text: page.battery.percent + "%"
            value: page.battery.pluggedIn ? page.panel.words.pluggedIn : page.battery.smoothedRemainingMsec > 0 ? KCoreAddons.Format.formatDuration(page.battery.smoothedRemainingMsec, KCoreAddons.FormatTypes.HideSeconds) : ""
        }
        Title { Layout.fillWidth: true; Layout.margins: 10; visible: page.battery.hasBatteries && modes.count > 0; text: page.panel.words.powerMode; font: Kirigami.Theme.smallFont; color: Kirigami.Theme.disabledTextColor; horizontalAlignment: Text.AlignLeft }
        Repeater {
            id: modes
            model: ["power-saver", "balanced", "performance"].filter(mode => Array.from(page.power.profiles).includes(mode))
            delegate: Line {
                required property string modelData
                Layout.fillWidth: true
                iconName: "battery-profile-" + (modelData === "power-saver" ? "powersave" : modelData) + "-symbolic"
                text: page.panel.modeName(modelData)
                chooses: true
                on: page.power.activeProfile === modelData
                busy: page.asked === modelData
                onClicked: if (!on) { page.asked = modelData; page.power.setProfile(modelData) }
            }
        }
    }
}
