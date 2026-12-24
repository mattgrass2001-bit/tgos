// The black picture with the shield, the same as the start picture before it and the loading picture after it, so that one goes over into the other
import QtQuick
import org.kde.kirigami as Kirigami

Rectangle {
    id: ground
    property bool shown: false
    color: "#000000"
    visible: opacity > 0
    opacity: shown ? 1 : 0
    Behavior on opacity { NumberAnimation { duration: Kirigami.Units.veryLongDuration; easing.type: Easing.InOutQuad } }
    Image {
        anchors.centerIn: parent
        source: "file:///usr/share/plasma/look-and-feel/org.tgos.dark.desktop/contents/splash/images/shield.svg"
        sourceSize: Qt.size(90, 90)
    }
}
