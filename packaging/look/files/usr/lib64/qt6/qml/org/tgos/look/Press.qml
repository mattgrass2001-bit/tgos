// The ground of everything that can be pressed: it answers the pointer at once, the press at once, and the keyboard's choice.
import QtQuick
import org.kde.kirigami as Kirigami

Item {
    id: press
    property bool hovered: false
    property bool pressed: false
    property bool chosen: false          // by the keyboard
    property real radius: 8

    Rectangle {
        id: ground
        anchors.fill: parent
        radius: press.radius
        color: Kirigami.Theme.textColor
        opacity: press.pressed ? 0.17 : press.chosen ? 0.12 : press.hovered ? 0.075 : 0

        // in without a delay, out softly
        Behavior on opacity {
            enabled: !press.pressed
            NumberAnimation { duration: Kirigami.Units.shortDuration; easing.type: Easing.OutCubic }
        }
    }

    // the ground alone is too faint for somebody who sees badly or sits far away, and looks for the place that Enter would press
    Rectangle {
        anchors.fill: parent
        visible: press.chosen
        radius: press.radius
        color: "transparent"
        border { width: 1; color: Kirigami.Theme.highlightColor }
    }
}
