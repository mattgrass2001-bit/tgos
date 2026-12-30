// A short word at the top right that goes by itself.
import QtQuick

Rectangle {
    id: toast
    property bool calm: false
    property string text
    property string icon
    property string about                // from whom it is, when it's a notice
    property var own: null               // and the sign of that program
    function say(words: string, drawing: string): void { text = words; icon = drawing; about = ""; own = null; there.target = 1; stay.restart() }
    function tell(one: var): void { say(one.title || one.from, "bell"); if (one.title) { about = one.from } own = one.icon || null }
    function leave(): void { stay.stop(); there.target = 0 }
    anchors { right: parent.right; top: parent.top; rightMargin: 54; topMargin: 54 }
    width: Math.min(900, line.width + 64); height: about ? 124 : 96
    radius: Look.tile
    color: Look.panel
    border { width: 2; color: Look.edge }
    visible: opacity > 0
    opacity: there.value
    transform: Translate { y: -40 * (1 - there.value) }
    Accessible.role: Accessible.AlertMessage
    Accessible.name: about ? about + ", " + text : text
    Timer { id: stay; interval: 4500; onTriggered: there.target = 0 }
    Spring { id: there; target: 0; calm: toast.calm }
    Row {
        id: line
        anchors.centerIn: parent
        spacing: 20
        Line { visible: !mark.there; anchors.verticalCenter: parent.verticalCenter; name: toast.icon }
        Own { id: mark; visible: there; anchors.verticalCenter: parent.verticalCenter; size: toast.about ? 64 : 48; icon: toast.own; other: "notifications" }
        Column {
            anchors.verticalCenter: parent.verticalCenter
            spacing: 2
            Words { visible: text !== ""; width: Math.min(implicitWidth, 740); text: toast.about; textFormat: Text.PlainText; elide: Text.ElideRight; maximumLineCount: 1; color: Look.mute; size: Look.small }
            Words { width: Math.min(implicitWidth, 740); text: toast.text; textFormat: Text.PlainText; elide: Text.ElideRight; maximumLineCount: 1; color: Look.text; size: Look.plain; weight: toast.about ? Font.DemiBold : Font.Normal }
        }
    }
}
