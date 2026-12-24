// The number on a button of the bar: unread messages, downloads. A solid mark at the corner of the picture, so that the picture can still answer to a press.
import QtQuick
import org.kde.kirigami as Kirigami
import org.tgos.look

Item {
    id: root
    readonly property bool aside: task.audioStreamIcon !== null          // the sign for sound has the other corner

    Rectangle {
        anchors { top: parent.top; topMargin: -3; right: root.aside ? undefined : parent.right; left: root.aside ? parent.left : undefined; rightMargin: -5; leftMargin: -5 }
        visible: task.smartLauncherItem?.countVisible ?? false
        height: Math.max(16, Math.ceil(number.implicitHeight) + 2)
        width: Math.max(height, Math.ceil(number.implicitWidth) + 10)
        radius: height / 2
        color: Kirigami.Theme.highlightColor
        Text {
            id: number
            anchors.centerIn: parent
            readonly property int count: task.smartLauncherItem?.count ?? 0
            text: count > 99 ? "99+" : count
            textFormat: Text.PlainText
            color: Kirigami.Theme.highlightedTextColor
            font: Fonts.mark
            renderType: Text.NativeRendering
        }
    }
}
