/* The picture between signing in and the desktop: the shield, and one thin line that fills while the desktop loads. Everything stands where it stands in the start picture
   (packaging/look/README.md), which comes before the sign-in page: so these are numbers, and not a share of the letters' size */
import QtQuick
import org.kde.kirigami as Kirigami

Rectangle {
    id: root

    property int stage                        // set by ksplashqml: 1 to 6
    readonly property bool still: Kirigami.Units.longDuration <= 1

    color: "#000000"

    // there from the first moment: the sign-in page ends with the same picture
    Image {
        anchors.centerIn: parent
        source: "images/shield.svg"
        sourceSize: Qt.size(90, 90)
    }

    Rectangle {
        anchors.horizontalCenter: parent.horizontalCenter
        y: Math.round(parent.height / 2) + 99
        width: 162
        height: 3
        radius: height / 2
        color: Qt.alpha("#f0f2f5", 0.2)
        opacity: root.stage >= 1 ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: root.still ? 0 : 420; easing.type: Easing.OutCubic } }

        Rectangle {
            height: parent.height
            radius: parent.radius
            color: "#f0f2f5"
            // never empty, and full at stage 5: at stage 6 the desktop is there and this program ends at once
            width: parent.width * Math.min(1, 0.08 + 0.92 * Math.max(0, root.stage - 1) / 4)
            Behavior on width { NumberAnimation { duration: root.still ? 0 : root.stage >= 5 ? 250 : 700; easing.type: Easing.OutCubic } }
        }
    }
}
