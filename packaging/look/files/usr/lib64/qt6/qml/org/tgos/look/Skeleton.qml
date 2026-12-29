// The place of something that is still being fetched: its shape, with a slow light over it.
import QtQuick
import org.kde.kirigami as Kirigami

Rectangle {
    id: shape
    radius: 8
    color: Kirigami.Theme.textColor
    opacity: 0.08

    SequentialAnimation on opacity {
        running: shape.visible && shape.Window.visibility !== Window.Hidden && !Standing.covered(shape.Screen) && Kirigami.Units.longDuration > 1
        loops: Animation.Infinite
        NumberAnimation { to: 0.15; duration: 700; easing.type: Easing.InOutSine }
        NumberAnimation { to: 0.08; duration: 700; easing.type: Easing.InOutSine }
    }
}
