// It shows the hidden ones. Without any there is no arrow.
import QtQuick
import org.kde.kirigami as Kirigami
import org.kde.plasma.core as PlasmaCore
import org.kde.plasma.plasmoid
import org.tgos.look

PlasmaCore.ToolTipArea {
    id: arrow
    required property var home
    readonly property bool open: home.open && (home.current === null || home.deeper || home.lines.some(entry => entry?.applet === home.current))
    property bool wasOpen: false

    parent: home.bar
    x: home.upright || home.turned ? 0 : home.width - width
    y: home.upright && !home.turned ? home.height - height : 0
    width: home.upright ? home.width : home.cell
    height: home.upright ? home.cell : home.height
    visible: home.start > 0
    activeFocusOnTab: true

    subText: open ? i18nd("plasma_applet_org.kde.plasma.systemtray", "Close popup") : i18nd("plasma_applet_org.kde.plasma.systemtray", "Show hidden icons")
    active: !home.open
    Accessible.role: Accessible.Button
    Accessible.name: subText
    Accessible.description: i18nd("plasma_applet_org.kde.plasma.systemtray", "Show all the items in the system tray in a popup")
    Accessible.onPressAction: press()
    Keys.onReturnPressed: press()
    Keys.onEnterPressed: press()
    Keys.onSpacePressed: press()
    function press(): void { if (open) { home.close() } else { home.show(null) } }

    MouseArea {
        id: area
        anchors.fill: parent
        hoverEnabled: true
        onPressed: { arrow.hideImmediately(); arrow.wasOpen = arrow.open }
        onClicked: if (arrow.wasOpen) { arrow.home.close() } else { arrow.home.show(null) }
    }
    Press {
        anchors { fill: parent; margins: 4; leftMargin: arrow.home.upright ? 4 : 1; rightMargin: anchors.leftMargin; topMargin: arrow.home.upright ? 1 : 4; bottomMargin: anchors.topMargin }
        radius: 12
        hovered: area.containsMouse || arrow.open
        pressed: area.pressed
        chosen: arrow.activeFocus
    }
    Kirigami.Icon {
        id: sign
        anchors.centerIn: parent
        width: arrow.home.size
        height: arrow.home.size
        source: Plasmoid.location === PlasmaCore.Types.TopEdge ? "arrow-down-symbolic" : Plasmoid.location === PlasmaCore.Types.LeftEdge ? "arrow-right-symbolic" : Plasmoid.location === PlasmaCore.Types.RightEdge ? "arrow-left-symbolic" : "arrow-up-symbolic"
        rotation: arrow.open ? 180 : 0
        scale: area.pressed ? 0.92 : 1
        Behavior on rotation { NumberAnimation { duration: Kirigami.Units.longDuration; easing.type: Easing.OutCubic } }
        Behavior on scale { NumberAnimation { duration: area.pressed ? Kirigami.Units.shortDuration / 2 : Kirigami.Units.longDuration; easing.type: Easing.OutCubic } }
    }
    Mark { on: arrow.home.calls; x: sign.x + sign.width - 8; y: sign.y }         // one of the hidden ones calls
}
