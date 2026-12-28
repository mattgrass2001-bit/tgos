// The face of a switch. What it stands in is what gets pressed.
import QtQuick
import org.kde.kirigami as Kirigami

Rectangle {
    id: switchFace
    property bool on: false
    property bool pressed: false

    implicitWidth: 34
    implicitHeight: 20
    radius: height / 2
    color: on ? Kirigami.Theme.highlightColor : Qt.alpha(Kirigami.Theme.textColor, 0.28)
    Behavior on color { ColorAnimation { duration: Kirigami.Units.shortDuration } }

    Rectangle {
        // the knob widens under the finger, so the press shows before anything is switched
        readonly property bool atEnd: switchFace.on !== (Application.layoutDirection === Qt.RightToLeft)
        width: switchFace.pressed ? 19 : 16
        height: 16
        radius: 8
        y: 2
        x: atEnd ? switchFace.width - width - 2 : 2
        color: "white"
        Behavior on x { NumberAnimation { duration: Kirigami.Units.longDuration; easing.type: Easing.OutCubic } }
        Behavior on width { NumberAnimation { duration: Kirigami.Units.shortDuration; easing.type: Easing.OutCubic } }
    }
}
