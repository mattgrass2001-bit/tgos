// A game or a program in the bar. Only its own spring moves it; the row follows, because the tile really gets wider.
import QtQuick

Item {
    id: tile
    property string name
    property string image                // "": the first letter of the name
    property bool here: false            // the controller is on it
    property bool pressed: false
    property bool running: false
    property bool calm: false
    property real side: 96
    readonly property real grown: focus_.value

    width: side + 58 * grown
    height: side
    Accessible.role: Accessible.Button
    Accessible.name: name
    Accessible.focusable: true
    Accessible.focused: here

    Spring { id: focus_; target: tile.here ? 1 : 0; calm: tile.calm }
    Spring { id: push; target: tile.pressed ? 1 : 0; response: tile.pressed ? Look.press : Look.quick; calm: tile.calm }

    Plate {
        id: plate
        anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom; bottomMargin: 6 * tile.grown }
        width: tile.side * (1 + 0.46 * tile.grown) * (1 - 0.07 * push.value)
        height: width
        radius: Look.key + (Look.tile - Look.key) * tile.grown
        grown: tile.grown
        image: tile.image
        largest: Qt.size(tile.side * 1.46, tile.side * 1.46)
        word: tile.name.charAt(0)
        wordSize: height * 0.42
    }
    Rectangle {                          // it is running
        anchors { horizontalCenter: parent.horizontalCenter; top: parent.bottom; topMargin: 9 }
        width: 9; height: 9; radius: 5
        color: Look.good
        visible: tile.running
    }
}
