// A game in the library: its cover, its name and the store it is from.
import QtQuick

Item {
    id: cover
    property string name
    property string image
    property string below
    property bool here: false
    property bool pressed: false
    property bool calm: false
    readonly property real grown: focus_.value

    Accessible.role: Accessible.Button
    Accessible.name: name
    Accessible.focusable: true
    Accessible.focused: here
    z: here ? 2 : grown > 0.01 ? 1 : 0

    Spring { id: focus_; target: cover.here ? 1 : 0; calm: cover.calm }
    Spring { id: push; target: cover.pressed ? 1 : 0; response: cover.pressed ? Look.press : Look.quick; calm: cover.calm }

    Plate {
        id: plate
        width: cover.width
        height: Math.round(width * 4 / 3)
        scale: (1 + 0.08 * cover.grown) * (1 - 0.05 * push.value)
        radius: Look.tile
        grown: cover.grown
        image: cover.image
        most: 1.08
        word: cover.name
        wordSize: 32
    }
    Column {
        y: plate.height + 16 + 14 * cover.grown
        x: 4 - 0.04 * plate.width * cover.grown           // at the left edge of the picture, also when that has grown
        width: cover.width - 8
        spacing: 2
        Text { id: called; width: parent.width; text: cover.name; textFormat: Text.PlainText; wrapMode: cover.here ? Text.Wrap : Text.NoWrap; maximumLineCount: cover.here ? 2 : 1; lineHeight: 0.9; elide: Text.ElideRight; color: Qt.rgba(1, 1, 1, 0.86 + 0.14 * cover.grown); font { pixelSize: Look.small; weight: Font.DemiBold } }
        Text { visible: called.lineCount < 2; width: parent.width; text: cover.below; textFormat: Text.PlainText; elide: Text.ElideRight; color: Look.mute; font.pixelSize: Look.small }
    }
}
