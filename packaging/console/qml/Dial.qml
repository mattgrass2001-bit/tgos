// The ring between the desktop and console mode. On the way in it lights up from cold to hot and then opens, and the home screen lies behind it. On the way back it closes and cools down.
// All of it is drawn from one clock that runs in the part of Qt that draws (Animator), so it goes on while the rest of the program is busy: the screens of console mode need up to a second until they are there.
import QtQuick
import QtQuick.Window

Item {
    id: dial
    property bool back: false            // on the way to the desktop
    property string word
    property real began: 0               // when it began to move, in another window (0: here and now)
    property real sheet: 1               // how much the sheet that it's on is enlarged (Main.qml)
    property bool opens: false           // it grows past the edges of the screen
    readonly property bool moves: clock.running || closing.running || opening.running
    readonly property int high: Math.max(1, Math.round(Window.height * (Window.window?.devicePixelRatio || Screen.devicePixelRatio)))         // of the screen, in its real dots
    function go(): void { clock.stop(); clock.from = began ? beats() : 0; clock.to = clock.from + 60 / Look.beat; clock.start() }
    function beats(): real { return Math.max(0.001, (Date.now() - began) / 1000 / Look.beat) }
    Component.onCompleted: { if (began) { go() } if (back) { go(); closing.start() } }
    onOpensChanged: if (opens) { opening.start() }
    function end(): void { clock.stop(); closing.stop(); opening.stop() }          // in a window that is gone an Animator never ends, and as long as one runs, Qt draws the other window anew all the time

    ShaderEffect {
        id: light
        property real t: 0               // in beats
        property real away: 0
        readonly property real back: dial.back ? 1 : 0
        readonly property real wide: width / Math.max(1, height)
        readonly property real grain: 1 / dial.high
        readonly property real span: face.dots / dial.high
        readonly property var emblem: face
        anchors.fill: parent
        blending: true
        fragmentShader: "dial.frag.qsb"
        Component.onCompleted: { if (dial.back) { away = 1 } if (dial.began) { t = dial.beats() } }
        UniformAnimator { id: clock; target: light; uniform: "t"; duration: 60000 }
        UniformAnimator { id: closing; target: light; uniform: "away"; from: 1; to: 0; duration: Look.closed; easing.type: Easing.InOutCubic }
        UniformAnimator { id: opening; target: light; uniform: "away"; from: 0; to: 1; duration: Look.parted; easing.type: Easing.InOutCubic }
    }
    Item {                               // a picture for the ring to draw, and not on the screen itself
        id: face
        readonly property int dots: 2 * Math.round(dial.high * 0.27)
        width: dial.height * light.span
        height: width
        visible: false
        layer { enabled: true; smooth: true; textureSize: Qt.size(face.dots, face.dots) }
        Image {
            anchors.centerIn: parent
            width: dial.height * 0.13
            height: width
            sourceSize: Qt.size(Math.round(dial.high * 0.13 * 1.5), 0)
            source: "shield.svg"
        }
        Words {
            sheet: dial.sheet
            anchors { horizontalCenter: parent.horizontalCenter; top: parent.verticalCenter; topMargin: dial.height * 0.18 }
            text: dial.word
            color: Look.text
            size: Math.round(dial.height * 0.0315); weight: Font.DemiBold
        }
    }
}
