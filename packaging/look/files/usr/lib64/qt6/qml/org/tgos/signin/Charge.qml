// How full the battery is, on a PC that has one
import QtQuick
import org.kde.kirigami as Kirigami
import org.kde.plasma.private.battery as Battery

Row {
    readonly property bool there: battery.hasInternalBatteries
    spacing: 6
    leftPadding: 6
    rightPadding: 6
    Accessible.role: Accessible.StaticText
    Accessible.name: i18nd("plasma_applet_org.kde.plasma.battery", "Battery at %1%", battery.percent)
    Battery.BatteryControlModel { id: battery }
    Kirigami.Icon {
        width: 22; height: 22
        source: "battery-" + String(Math.round(battery.percent / 10) * 10).padStart(3, "0") + (battery.pluggedIn ? "-charging" : "") + "-symbolic"
    }
    Text {
        anchors.verticalCenter: parent.verticalCenter
        text: i18ndc("kcm_energyinfo", "Battery charge percentage", "%1%", battery.percent)
        textFormat: Text.PlainText
        color: Kirigami.Theme.textColor
        font: Kirigami.Theme.defaultFont
        renderType: Text.NativeRendering
    }
}
