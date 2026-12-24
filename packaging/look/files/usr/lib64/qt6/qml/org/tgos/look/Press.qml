// The ground of everything that can be pressed: it answers the pointer at once, the press at once, and the keyboard's choice.
import QtQuick
import org.kde.kirigami as Kirigami

Rectangle {
    id: ground
    property bool hovered: false
    property bool pressed: false
    property bool chosen: false          // by the keyboard

    radius: 8
    color: Kirigami.Theme.textColor
    opacity: pressed ? 0.17 : chosen ? 0.12 : hovered ? 0.075 : 0

    // in without a delay, out softly
    Behavior on opacity {
        enabled: !ground.pressed
        NumberAnimation { duration: Kirigami.Units.shortDuration; easing.type: Easing.OutCubic }
    }
}
