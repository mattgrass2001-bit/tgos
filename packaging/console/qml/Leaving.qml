// The PC is on its way to off. Nothing on the desktop can be answered from here, so when it takes long the screens can be used again.
import QtQuick

Rectangle {
    id: leaving
    property bool open: false
    property bool calm: false
    property bool held: false
    property bool ring: false            // the way to the desktop has its own picture, and words only when it takes long
    readonly property bool slow: waited >= 3
    property string text
    property string about                // what holds it up. KDE has asked a program and waits, and nothing here can call that off
    property bool hides: true            // it can be put aside when it takes long
    readonly property bool long: hides && waited >= 20
    property int waited: 0
    function move(x: int, y: int): bool { return nudge.go(x, y) }
    function act(): void { nudge.go(0, 1) }
    function refuse(): void { nudge.go(1, 0) }
    onOpenChanged: if (open) { waited = 0 }
    Timer { interval: 1000; repeat: true; running: leaving.open && !leaving.long; onTriggered: leaving.waited++ }

    color: ring ? "transparent" : "#07090d"
    visible: opacity > 0
    opacity: show.value
    Spring { id: show; target: leaving.open ? 1 : 0; response: 0.4; calm: leaving.calm }
    Accessible.role: Accessible.AlertMessage
    Accessible.name: leaving.text
    MouseArea { anchors.fill: parent }
    Column {
        anchors { centerIn: parent; verticalCenterOffset: leaving.ring ? 400 : 0 }
        opacity: leaving.ring && !leaving.slow ? 0 : 1
        Behavior on opacity { NumberAnimation { duration: 200 } }
        spacing: 30
        transform: Translate { x: nudge.x; y: nudge.y }
        Row {
            anchors.horizontalCenter: parent.horizontalCenter
            spacing: 24
            Ring { anchors.verticalCenter: parent.verticalCenter; calm: leaving.calm }
            Text { text: leaving.text; color: Look.text; font { pixelSize: 44; weight: Font.DemiBold } }
        }
        Text { visible: leaving.long; anchors.horizontalCenter: parent.horizontalCenter; text: leaving.about; color: Look.mute; font.pixelSize: 32 }
    }
    Hint { visible: leaving.long; anchors { right: parent.right; rightMargin: 96; bottom: parent.bottom; bottomMargin: 60 } button: "no"; text: qsTr("Hide") }
    Nudge { id: nudge; calm: leaving.calm }
}
