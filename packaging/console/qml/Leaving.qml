// The PC is on its way to off. Nothing on the desktop can be answered from here, so there is a way back when it takes long.
import QtQuick

Rectangle {
    id: leaving
    property bool open: false
    property bool calm: false
    property bool held: false
    property string text
    readonly property bool long: waited >= 20
    property int waited: 0
    function move(x: int, y: int): bool { return nudge.go(x, y) }
    function act(): void { nudge.go(0, 1) }
    function refuse(): void { nudge.go(1, 0) }
    onOpenChanged: if (open) { waited = 0 }
    Timer { interval: 1000; repeat: true; running: leaving.open && !leaving.long; onTriggered: leaving.waited++ }

    color: "#07090d"
    visible: opacity > 0
    opacity: show.value
    Spring { id: show; target: leaving.open ? 1 : 0; response: 0.4; calm: leaving.calm }
    Accessible.role: Accessible.AlertMessage
    Accessible.name: leaving.text
    MouseArea { anchors.fill: parent }
    Column {
        anchors.centerIn: parent
        spacing: 30
        transform: Translate { x: nudge.x; y: nudge.y }
        Row {
            anchors.horizontalCenter: parent.horizontalCenter
            spacing: 24
            Ring { anchors.verticalCenter: parent.verticalCenter; calm: leaving.calm }
            Text { text: leaving.text; color: Look.text; font { pixelSize: 44; weight: Font.DemiBold } }
        }
        Text { visible: leaving.long; anchors.horizontalCenter: parent.horizontalCenter; text: qsTr("A program on the desktop may be asking something."); color: Look.mute; font.pixelSize: 32 }
    }
    Hint { visible: leaving.long; anchors { right: parent.right; rightMargin: 96; bottom: parent.bottom; bottomMargin: 60 } button: "no"; text: qsTr("Back") }
    Nudge { id: nudge; calm: leaving.calm }
}
