// A short word at the top right that goes by itself.
import QtQuick

Rectangle {
    id: toast
    property bool calm: false
    property string text
    property string icon
    function say(words: string, drawing: string): void { text = words; icon = drawing; there.target = 1; stay.restart() }
    function leave(): void { stay.stop(); there.target = 0 }
    anchors { right: parent.right; top: parent.top; rightMargin: 54; topMargin: 54 }
    width: Math.min(900, line.width + 64); height: 96
    radius: Look.tile
    color: Look.panel
    border { width: 2; color: Look.edge }
    visible: opacity > 0
    opacity: there.value
    transform: Translate { y: -40 * (1 - there.value) }
    Accessible.role: Accessible.AlertMessage
    Accessible.name: text
    Timer { id: stay; interval: 4500; onTriggered: there.target = 0 }
    Spring { id: there; target: 0; calm: toast.calm }
    Row {
        id: line
        anchors.centerIn: parent
        spacing: 20
        Line { anchors.verticalCenter: parent.verticalCenter; name: toast.icon }
        Text { anchors.verticalCenter: parent.verticalCenter; width: Math.min(implicitWidth, 780); text: toast.text; textFormat: Text.PlainText; elide: Text.ElideRight; maximumLineCount: 1; color: Look.text; font { pixelSize: Look.plain } }
    }
}
