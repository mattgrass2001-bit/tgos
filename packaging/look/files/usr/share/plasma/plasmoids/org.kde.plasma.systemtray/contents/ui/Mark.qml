// Something wants to be seen. It does not blink: it stays until the program says that it was.
import QtQuick
import org.kde.kirigami as Kirigami

Rectangle {
    property bool on: false
    x: parent.width - 6
    y: -2
    width: 8
    height: 8
    radius: 4
    color: Kirigami.Theme.highlightColor
    visible: opacity > 0
    opacity: on ? 1 : 0
    Behavior on opacity { NumberAnimation { duration: Kirigami.Units.shortDuration; easing.type: Easing.OutCubic } }
}
