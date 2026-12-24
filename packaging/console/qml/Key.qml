// Something to press: a line of a list, or a block with its drawing above the word. It is white while the controller is on it.
import QtQuick
import QtQuick.Effects

Item {
    id: key
    property string text
    property string icon
    property string value                // what it is set to, on the right
    property string letter               // the button of the controller that does the same
    property real level: -1              // 0 to 1: a slider stands where the word would be
    property bool tall: false
    property bool here: false
    property bool pressed: false
    property bool calm: false
    readonly property color ink: here ? "#15181d" : "#f0f2f5"
    signal clicked

    implicitWidth: words.implicitWidth + 68
    implicitHeight: tall ? 128 : 76
    z: here ? 1 : 0
    Accessible.role: level < 0 ? Accessible.Button : Accessible.Slider
    Accessible.name: value ? text + ", " + value : text

    Spring { id: focus_; target: key.here ? 1 : 0; calm: key.calm }
    Spring { id: push; target: key.pressed ? 1 : 0; response: key.pressed ? 0.09 : 0.26; calm: key.calm }

    Item {
        id: body
        anchors.fill: parent
        scale: (1 + (key.tall ? 0.045 : 0.018) * focus_.value) * (1 - 0.05 * push.value)
        Rectangle { anchors { fill: parent; topMargin: 14 } radius: face.radius; color: "black"; opacity: 0.4 * focus_.value; visible: opacity > 0.01; layer.enabled: visible; layer.effect: MultiEffect { blurEnabled: true; blur: 1; blurMax: 32; autoPaddingEnabled: true } }
        Rectangle {
            id: face
            anchors.fill: parent
            radius: key.tall ? 26 : 22
            color: key.here ? "white" : key.tall ? "#1affffff" : "#00ffffff"
            Behavior on color { ColorAnimation { duration: key.calm ? 0 : 110 } }
        }
        Column {
            id: block
            visible: key.tall
            anchors.centerIn: parent
            spacing: 10
            Line { anchors.horizontalCenter: parent.horizontalCenter; name: key.tall ? key.icon : ""; size: 42; color: key.ink }
            Text { anchors.horizontalCenter: parent.horizontalCenter; text: key.text; textFormat: Text.PlainText; color: key.ink; font { pixelSize: 28; weight: Font.DemiBold } }
        }
        Row {
            id: words
            visible: !key.tall
            x: 24
            anchors.verticalCenter: parent.verticalCenter
            spacing: 24
            Line { visible: key.icon !== ""; anchors.verticalCenter: parent.verticalCenter; name: key.tall ? "" : key.icon; color: key.ink }
            Text { visible: key.level < 0; text: key.text; textFormat: Text.PlainText; color: key.ink; font { pixelSize: 32; weight: Font.Medium } }
        }
        Text {
            id: right
            visible: !key.tall && text !== ""
            anchors { right: parent.right; rightMargin: 24; verticalCenter: parent.verticalCenter }
            width: Math.min(implicitWidth, key.width - words.width - 88)
            text: key.level < 0 ? key.value : Math.round(key.level * 100)
            textFormat: Text.PlainText
            elide: Text.ElideRight
            color: key.here ? "#4d5561" : "#b3f0f2f5"
            font { pixelSize: 30; features: { "tnum": 1 } }
        }
        Rectangle {
            id: rail
            visible: key.level >= 0
            x: 84
            anchors.verticalCenter: parent.verticalCenter
            width: key.width - x - 116
            height: 12; radius: 6
            color: key.here ? "#cfd5de" : "#38ffffff"
            Rectangle {
                width: rail.width * Math.max(0, Math.min(1, slide.value)); height: 12; radius: 6
                color: key.here ? "#3b82e0" : "white"
                Rectangle { anchors { horizontalCenter: parent.right; verticalCenter: parent.verticalCenter } width: 32; height: 32; radius: 16; color: key.here ? "#3b82e0" : "white" }
            }
            Spring { id: slide; target: key.level; response: 0.18; calm: key.calm }
        }
        Rectangle {
            visible: key.letter !== ""
            anchors { right: parent.right; top: parent.top; margins: 12 }
            width: 34; height: 34; radius: 17
            color: key.here ? "#1a15181d" : "#2effffff"
            border { width: 2; color: key.here ? "#8015181d" : "#73ffffff" }
            Text { anchors.centerIn: parent; text: key.letter; color: key.ink; font { pixelSize: 19; weight: Font.Bold } }
        }
    }
    MouseArea { anchors.fill: parent; onClicked: key.clicked() }
}
