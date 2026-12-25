// A line of a list that opens below itself, for what a press on the line alone must not do. It stands in Rows, and says there what it is called.
import QtQuick
import QtQuick.Layouts
import org.kde.kirigami as Kirigami
import org.tgos.look

Item {
    id: fold
    required property var rows
    required property string key
    required property bool opened
    readonly property alias line: line
    readonly property bool marked: line.activeFocus
    readonly property bool still: !growing.running
    default property alias below: below.data
    signal pressed

    function take(): void { line.forceActiveFocus(Qt.TabFocusReason) }
    onMarkedChanged: if (marked) { rows.hold(this) }
    onKeyChanged: rows.moved(this)
    onOpenedChanged: rows.calm()

    width: rows.across
    height: line.implicitHeight + (opened ? below.implicitHeight + 8 : 0)
    clip: true
    Behavior on height { NumberAnimation { id: growing; duration: Kirigami.Units.longDuration; easing.type: Easing.OutCubic } }

    Line {
        id: line
        width: parent.width
        chooses: true
        open: fold.opened
        onClicked: fold.pressed()
    }
    RowLayout {
        id: below
        anchors { left: parent.left; right: parent.right; top: line.bottom; topMargin: 4; leftMargin: 44; rightMargin: 4 }
        visible: fold.opened
        spacing: 6
    }
}
