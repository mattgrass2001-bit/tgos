// How far a program is with a download or a copy: a line below its picture, in the place of the dots.
import QtQuick
import QtQuick.Templates as T
import org.kde.kirigami as Kirigami
import org.tgos.look

T.ProgressBar {
    id: control
    from: 0
    to: 100
    value: task.smartLauncherItem?.progress ?? 0

    contentItem: Item {
        Rectangle {
            anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom; bottomMargin: 5 }
            width: Math.min(32, parent.width - 12)
            height: 6
            radius: height / 2
            color: Kirigami.Theme.backgroundColor
            Rectangle {
                anchors { fill: parent; margins: 1 }
                radius: height / 2
                color: Qt.alpha(Kirigami.Theme.textColor, 0.2)
                Rectangle {
                    anchors { top: parent.top; bottom: parent.bottom }
                    x: control.mirrored ? parent.width - width : 0
                    width: Math.max(height, parent.width * control.position)
                    radius: height / 2
                    color: Kirigami.Theme.highlightColor
                    Behavior on width { enabled: !Standing.covered(control.Screen); NumberAnimation { duration: Kirigami.Units.longDuration; easing.type: Easing.OutCubic } }
                }
            }
        }
    }
}
