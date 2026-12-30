// What the buttons of the controller do now. One line for all pages, menus and questions, always at the bottom right of the screen; they end above it.
import QtQuick

Item {
    id: hints
    property var list: []                // [{button, text}]; the page that has the buttons says them
    property bool calm: false
    property bool grounded: false        // a program can be seen behind it, which may be white
    property var shown: []
    readonly property string now: JSON.stringify(list)
    height: 44
    onNowChanged: if (calm || !shown.length || !list.length && line.opacity === 0) { swap.stop(); shown = list; line.opacity = 1 } else { swap.restart() }
    onCalmChanged: if (calm && swap.running) { swap.complete() }
    Component.onCompleted: shown = list
    SequentialAnimation {
        id: swap
        NumberAnimation { target: line; property: "opacity"; to: 0; duration: 80 }
        ScriptAction { script: hints.shown = hints.list }
        NumberAnimation { target: line; property: "opacity"; to: 1; duration: 140 }
    }
    Rectangle {
        anchors { fill: line; leftMargin: -30; rightMargin: -30; topMargin: -10; bottomMargin: -10 }
        radius: height / 2
        color: Look.panel
        border { width: 1; color: Look.edge }
        opacity: hints.grounded ? 0.94 * line.opacity : 0
        visible: opacity > 0 && line.width > 0
    }
    Row {
        id: line
        anchors { right: parent.right; verticalCenter: parent.verticalCenter }
        spacing: 44
        Repeater { model: hints.shown; Hint { required property var modelData; button: modelData.button; text: modelData.text } }
    }
}
