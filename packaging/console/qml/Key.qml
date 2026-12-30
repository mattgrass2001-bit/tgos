// Something to press: a line of a list, or a block with its drawing above the word. It is white while the controller is on it.
import QtQuick
import QtQuick.Effects

Item {
    id: key
    property string text
    property string icon
    property var own: null               // or the icon of a program
    property string value                // what it is set to, on the right
    property string button               // the button of the controller that does the same (Sign.qml)
    property string head                 // not a button: a word above others
    property string about                // a smaller line below the text
    property real level: -1              // 0 to 1: a slider stands where the word would be
    property int toggled: -1             // 0 or 1: a switch on the right
    property bool marked: false          // the one that is chosen or connected
    property bool opens: false           // there is more behind it
    property bool busy: false
    property bool current: false         // its page is open, and the controller is on that page
    property bool tall: false
    property bool here: false
    property bool pressed: false
    property bool calm: false
    readonly property color ink: here ? Look.ink : Look.text
    signal clicked
    signal pointed                       // the mouse has gone there
    signal slid(real to)                 // the mouse has put the slider there

    implicitWidth: tall ? 214 : Math.max(name.implicitWidth, second.visible ? second.implicitWidth : 0) + words.start + 48 + more.width
    implicitHeight: tall ? 128 : about ? 112 : 76
    z: here ? 1 : 0
    Accessible.ignored: head !== ""
    Accessible.role: toggled >= 0 ? Accessible.Switch : level < 0 ? Accessible.Button : Accessible.Slider
    Accessible.checked: toggled === 1 || marked
    Accessible.name: value ? text + ", " + value : text
    Accessible.focusable: true
    Accessible.focused: here

    Words { visible: key.head !== ""; anchors { left: parent.left; leftMargin: 24; bottom: parent.bottom; bottomMargin: 10 } text: key.head; color: Look.mute; size: Look.small; weight: Font.DemiBold }
    Spring { id: focus_; target: key.here ? 1 : 0; calm: key.calm }
    Spring { id: push; readonly property bool down: key.pressed || key.here && press.down; target: down ? 1 : 0; response: down ? Look.press : Look.quick; calm: key.calm }

    Item {
        id: body
        anchors.fill: parent
        scale: (1 + (key.tall ? 0.045 * focus_.value : 0)) * (1 - (key.tall ? 0.05 : 0.02) * push.value)
        Rectangle { anchors { fill: parent; topMargin: 14 } radius: face.radius; color: "black"; opacity: 0.4 * focus_.value; visible: opacity > 0.01; layer.enabled: visible; layer.effect: MultiEffect { blurEnabled: true; blur: 1; blurMax: 32; autoPaddingEnabled: true } }
        Rectangle {
            id: face
            readonly property real grown: key.tall ? 0 : focus_.value            // the ground of a line, and never its words, so they stay in one column
            anchors { fill: parent; leftMargin: -5 * grown; rightMargin: -5 * grown; topMargin: -2 * grown; bottomMargin: -2 * grown }
            radius: Look.key
            color: key.here ? "white" : key.tall ? "#1affffff" : key.current ? Look.edge : "#00ffffff"
            Behavior on color { ColorAnimation { duration: key.calm ? 0 : 110 } }
        }
        Column {
            id: block
            visible: key.tall
            anchors.centerIn: parent
            spacing: 10
            Line { visible: key.icon !== ""; anchors.horizontalCenter: parent.horizontalCenter; name: key.tall ? key.icon : ""; size: 42; color: key.ink }
            Words { inside: body.scale; anchors.horizontalCenter: parent.horizontalCenter; width: Math.min(implicitWidth, key.width - 24); text: key.text; textFormat: Text.PlainText; elide: Text.ElideRight; maximumLineCount: 1; color: key.ink; size: Look.small; weight: Font.DemiBold }
        }
        Row {
            id: words
            visible: !key.tall
            readonly property int start: key.icon !== "" || key.own ? 84 : 24
            x: 24
            anchors.verticalCenter: parent.verticalCenter
            spacing: 24
            Line { visible: key.icon !== ""; anchors.verticalCenter: parent.verticalCenter; name: key.tall ? "" : key.icon; color: key.ink }
            Own { visible: !!key.own; anchors.verticalCenter: parent.verticalCenter; icon: key.own }
            Column {
                visible: key.level < 0
                anchors.verticalCenter: parent.verticalCenter
                spacing: 2
                Words { inside: body.scale; id: name; width: Math.min(implicitWidth, key.width - 48 - words.start - more.width); text: key.text; textFormat: Text.PlainText; elide: Text.ElideRight; maximumLineCount: 1; color: key.ink; size: Look.plain }
                Words { inside: body.scale; id: second; visible: key.about !== ""; width: Math.min(implicitWidth, key.width - 48 - words.start - more.width); text: key.about; textFormat: Text.PlainText; elide: Text.ElideRight; maximumLineCount: 1; color: key.here ? Look.inkMute : Look.mute; size: Look.small }
            }
        }
        Row {
            id: more
            visible: !key.tall
            anchors { right: parent.right; rightMargin: 24; verticalCenter: parent.verticalCenter }
            spacing: 16
            Words {
                inside: body.scale
                visible: text !== ""
                anchors.verticalCenter: parent.verticalCenter
                width: Math.min(implicitWidth, key.level < 0 ? key.width * 0.5 : 120)
                text: key.level < 0 ? key.value : Math.round(key.level * 100)
                textFormat: Text.PlainText
                elide: Text.ElideRight
                maximumLineCount: 1
                color: key.here ? Look.inkMute : Look.mute
                size: Look.plain; even: true
            }
            Ring { visible: key.busy; anchors.verticalCenter: parent.verticalCenter; calm: key.calm; color: key.here ? Look.inkMute : Look.text }
            Line { visible: key.marked && !key.busy; anchors.verticalCenter: parent.verticalCenter; name: key.marked ? "check" : ""; color: key.here ? Look.ink : Look.active }
            Line { visible: key.opens && !key.busy; anchors.verticalCenter: parent.verticalCenter; name: key.opens ? "chevron-right" : ""; size: 32; color: key.here ? Look.inkMute : Look.mute }
            Rectangle {
                visible: key.toggled >= 0
                anchors.verticalCenter: parent.verticalCenter
                width: 76; height: 44; radius: 22
                color: key.toggled === 1 ? Look.blue : key.here ? "#b9c0ca" : "#40ffffff"
                Behavior on color { ColorAnimation { duration: key.calm ? 0 : 160 } }
                Rectangle { x: 4 + 32 * way.value; anchors.verticalCenter: parent.verticalCenter; width: 36; height: 36; radius: 18; color: "white" }
                Spring { id: way; target: key.toggled === 1 ? 1 : 0; response: Look.quick; calm: key.calm }
            }
        }
        Rectangle {
            id: rail
            visible: key.level >= 0
            x: 84
            anchors.verticalCenter: parent.verticalCenter
            width: key.width - x - 116
            height: 12; radius: 6
            color: key.here ? Look.mute : "#38ffffff"
            Rectangle {
                width: rail.width * Math.max(0, Math.min(1, slide.value)); height: 12; radius: 6
                color: Look.blue
                Rectangle { anchors { horizontalCenter: parent.right; verticalCenter: parent.verticalCenter } width: 32; height: 32; radius: 16; color: key.here ? Look.blue : "white" }
            }
            Spring { id: slide; target: key.level; response: Look.quick; calm: key.calm }
        }
        Rectangle {
            visible: key.button !== ""
            anchors { right: parent.right; top: parent.top; margins: 12 }
            width: 34; height: 34; radius: 17
            color: key.here ? "#1a15181d" : "#2effffff"
            border { width: 2; color: key.here ? Look.inkMute : "#73ffffff" }
            Sign { anchors.centerIn: parent; inside: body.scale; button: key.button; color: key.ink }
        }
    }
    Press {
        id: press
        property bool slides: false
        onPointed: key.pointed()
        onDragged: begins => { if (begins) { slides = key.level >= 0 && x_ > rail.x - 20 } if (slides) { key.slid(Math.max(0, Math.min(1, (x_ - rail.x) / rail.width))) } }
        onClicked: if (!slides) { key.clicked() }
    }
}
