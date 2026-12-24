// Darkens the picture where words stand on it. TGOS's own picture is dark already and needs little: from the upper and from the lower edge, over the whole width, so that its
// curves stay one line. On any other picture white letters have to be readable too, so all of it gets darker
import QtQuick
import org.kde.kirigami as Kirigami

Item {
    id: veil
    property bool ownPicture: false
    property bool below: true            // there are words in the lower part
    readonly property color dark: Qt.darker(Kirigami.Theme.backgroundColor, 5)

    Rectangle { anchors.fill: parent; visible: !veil.ownPicture; color: Qt.alpha(veil.dark, 0.58) }
    Rectangle {
        anchors { left: parent.left; right: parent.right; top: parent.top }
        height: parent.height / 3
        visible: veil.ownPicture
        gradient: Gradient {
            GradientStop { position: 0; color: Qt.alpha(veil.dark, 0.4) }
            GradientStop { position: 1; color: Qt.alpha(veil.dark, 0) }
        }
    }
    Rectangle {
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
        height: parent.height / 3
        visible: veil.ownPicture && opacity > 0
        opacity: veil.below ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: Kirigami.Units.longDuration; easing.type: Easing.OutCubic } }
        gradient: Gradient {
            GradientStop { position: 0; color: Qt.alpha(veil.dark, 0) }
            GradientStop { position: 1; color: Qt.alpha(veil.dark, 0.4) }
        }
    }
}
