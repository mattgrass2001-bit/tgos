/* The picture between signing in and the desktop: the shield and one thin line that fills while the desktop loads. */
import QtQuick
import org.kde.kirigami as Kirigami

Rectangle {
    id: root

    property int stage                        // set by ksplashqml: 1 to 6
    readonly property bool still: Kirigami.Units.longDuration <= 1

    color: "#000000"
    onStageChanged: if (stage >= 1) content.opacity = 1

    Item {
        id: content
        anchors.fill: parent
        opacity: 0

        Behavior on opacity {
            NumberAnimation { duration: root.still ? 0 : 420; easing.type: Easing.OutCubic }
        }

        Image {
            id: shield
            readonly property real size: Kirigami.Units.gridUnit * 5

            anchors.centerIn: parent
            asynchronous: true
            source: "images/shield.svg"
            sourceSize: Qt.size(size, size)
        }

        Rectangle {
            id: track
            anchors.horizontalCenter: parent.horizontalCenter
            anchors.top: shield.bottom
            anchors.topMargin: Kirigami.Units.gridUnit * 3
            width: Kirigami.Units.gridUnit * 9
            height: 3
            radius: 1.5
            color: Qt.alpha("#f0f2f5", 0.2)      // as in the start picture, which this one takes over from

            Rectangle {
                height: parent.height
                radius: parent.radius
                color: "#f0f2f5"
                // never empty, and full at stage 5: at stage 6 the desktop is there and this program ends at once
                width: parent.width * Math.min(1, 0.08 + 0.92 * Math.max(0, root.stage - 1) / 4)

                Behavior on width {
                    NumberAnimation { duration: root.still ? 0 : root.stage >= 5 ? 250 : 700; easing.type: Easing.OutCubic }
                }
            }
        }
    }
}
