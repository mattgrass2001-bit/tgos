// A picture with round corners that stands above its neighbors when the controller is on it: shadow, picture or name, and a ring in white and near-black that can be seen on every picture.
import QtQuick
import QtQuick.Effects

Item {
    id: plate
    property string image
    property string word                 // what stands there without a picture
    property real wordSize: 40
    property real grown: 0
    property real radius: Look.key
    property real most: 1                // how much larger it gets when the controller is on it
    property size largest: Qt.size(width, height)          // the picture is loaded for that size, once
    readonly property size full: { const k = plate.grown > 0 ? plate.most : 1; return Look.dots(plate.width * k, plate.height * k) }
    readonly property bool there: picture.status === Image.Ready

    Rectangle {                      // the shadow it throws when it stands above the others
        anchors { fill: parent; topMargin: 12 }
        radius: art.radius
        color: "black"
        opacity: 0.55 * plate.grown
        visible: opacity > 0.01
        layer.enabled: visible
        layer.effect: MultiEffect { blurEnabled: true; blur: 1; blurMax: 40; autoPaddingEnabled: true }
    }
    Rectangle {
        id: art
        anchors.fill: parent
        radius: plate.radius
        gradient: Gradient { GradientStop { position: 0; color: "#343b48" } GradientStop { position: 1; color: "#1c2027" } }
        Words {
            anchors.centerIn: parent
            visible: picture.status !== Image.Ready
            text: plate.word
            inside: plate.scale
            color: Look.text
            width: parent.width - 32
            horizontalAlignment: Text.AlignHCenter
            textFormat: Text.PlainText
            wrapMode: Text.Wrap
            maximumLineCount: 4
            elide: Text.ElideRight
            readonly property int longest: Math.max(1, ...plate.word.split(/\s/).map(w => w.length))
            size: Math.min(plate.wordSize, Math.max(24, width / longest / 0.62)); weight: Font.DemiBold          // no word is broken in two
        }
        Image {
            id: picture
            anchors.fill: parent
            source: plate.image
            sourceSize: Look.dots(plate.largest.width * plate.most, plate.largest.height * plate.most)
            fillMode: Image.PreserveAspectCrop
            asynchronous: true
            visible: false
            layer { enabled: true; smooth: true; textureSize: plate.full }
        }
        Rectangle { id: shape; anchors.fill: parent; radius: art.radius; visible: false; layer { enabled: true; smooth: true; textureSize: plate.full } }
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
    Rectangle { anchors { fill: parent; margins: 4 * plate.grown } radius: art.radius - 4; color: "transparent"; border { width: 2; color: "#080a0e" } opacity: 0.7 * plate.grown }
    Rectangle { anchors.fill: parent; radius: art.radius; color: "transparent"; border { width: 1 + 4 * plate.grown; color: Qt.rgba(1, 1, 1, 0.16 + 0.84 * plate.grown) } }
}
