// A game or a program in the bar. Only its own spring moves it; the row follows, because the tile really gets wider.
import QtQuick
import QtQuick.Effects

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

    Spring { id: focus_; target: tile.here ? 1 : 0; calm: tile.calm }
    Spring { id: push; target: tile.pressed ? 1 : 0; response: tile.pressed ? 0.09 : 0.26; calm: tile.calm }

    Item {
        id: plate
        anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom; bottomMargin: 6 * tile.grown }
        width: tile.side * (1 + 0.46 * tile.grown) * (1 - 0.07 * push.value)
        height: width

        Rectangle {                      // the shadow it throws when it stands above the others
            anchors { fill: parent; topMargin: 12 }
            radius: art.radius
            color: "black"
            opacity: 0.55 * tile.grown
            visible: opacity > 0.01
            layer.enabled: visible
            layer.effect: MultiEffect { blurEnabled: true; blur: 1; blurMax: 40; autoPaddingEnabled: true }
        }
        Rectangle {
            id: art
            anchors.fill: parent
            radius: 24 + 10 * tile.grown
            gradient: Gradient { GradientStop { position: 0; color: "#343b48" } GradientStop { position: 1; color: "#1c2027" } }
            Text {
                anchors.centerIn: parent
                visible: picture.status !== Image.Ready
                text: tile.name.charAt(0)
                color: "#e6e9ee"
                font { pixelSize: parent.height * 0.42; weight: Font.DemiBold }
            }
            Image {
                id: picture
                anchors.fill: parent
                source: tile.image
                sourceSize: Qt.size(320, 320)
                fillMode: Image.PreserveAspectCrop
                asynchronous: true
                visible: false
            }
            Rectangle { id: shape; anchors.fill: parent; radius: art.radius; visible: false; layer.enabled: true }
            MultiEffect {
                anchors.fill: parent
                source: picture
                maskEnabled: true
                maskSource: shape
                maskThresholdMin: 0.5
                maskSpreadAtMin: 1
                opacity: picture.status === Image.Ready ? 1 : 0
                Behavior on opacity { NumberAnimation { duration: 220 } }
            }
        }
        Rectangle { anchors { fill: parent; margins: 4 * tile.grown } radius: art.radius - 4; color: "transparent"; border { width: 2; color: "#080a0e" } opacity: 0.7 * tile.grown }
        Rectangle { anchors.fill: parent; radius: art.radius; color: "transparent"; border { width: 1 + 4 * tile.grown; color: Qt.rgba(1, 1, 1, 0.16 + 0.84 * tile.grown) } }
    }
    Rectangle {                          // it is running
        anchors { horizontalCenter: parent.horizontalCenter; top: parent.bottom; topMargin: 9 }
        width: 9; height: 9; radius: 5
        color: "#5cc792"
        visible: tile.running
    }
}
