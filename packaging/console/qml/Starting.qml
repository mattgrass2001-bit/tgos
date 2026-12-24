// Between the press of Play and the picture of the game.
import QtQuick
import QtQuick.Shapes

Item {
    id: starting
    property var game: null
    property bool calm: false
    property bool held: false
    property bool failed: false
    property bool opened: false          // its window is there, behind or in front of us
    property int waited: 0               // seconds since the start

    function begin(entry, asked: bool): void { game = entry; failed = !asked; opened = false; waited = 0 }
    Timer { interval: 1000; repeat: true; running: starting.visible && !starting.failed && !starting.opened; onTriggered: starting.waited++ }

    function move(x: int, y: int): bool { return nudge.go(x, y) }
    function act(): void { nudge.go(0, 1) }

    Rectangle { anchors.fill: parent; color: "#07090d" }
    Backdrop { anchors.fill: parent; calm: starting.calm; now: true; image: starting.game ? starting.game.hero || starting.game.wide || "" : "" }
    Rectangle { anchors.fill: parent; color: "#8004060a" }
    Name { anchors.centerIn: parent; width: 1500; centered: true; game: starting.game; transform: Translate { x: nudge.x; y: nudge.y } }
    Row {
        anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom; bottomMargin: 100 }
        spacing: 20
        Shape {
            id: ring
            visible: !starting.failed && !starting.opened
            width: 36; height: 36
            anchors.verticalCenter: parent.verticalCenter
            preferredRendererType: Shape.CurveRenderer
            ShapePath { strokeColor: "#ccffffff"; strokeWidth: 4; fillColor: "transparent"; capStyle: ShapePath.RoundCap; PathAngleArc { centerX: 18; centerY: 18; radiusX: 16; radiusY: 16; startAngle: 0; sweepAngle: 270 } }
            RotationAnimator on rotation { running: ring.visible && starting.visible; from: 0; to: 360; duration: starting.calm ? 2400 : 800; loops: Animation.Infinite }
        }
        Text { text: starting.failed ? qsTr("It didn’t start. Try it from %1 on the desktop.").arg(starting.game?.store ?? "") : starting.opened ? qsTr("Running") : starting.waited < 20 ? qsTr("Starting…") : qsTr("Still starting. The first time takes longer."); textFormat: Text.PlainText; color: "#f0f2f5"; font.pixelSize: 32 }
    }
    Hint { anchors { right: parent.right; rightMargin: 96; bottom: parent.bottom; bottomMargin: 60 } letter: "B"; text: qsTr("Back") }
    Nudge { id: nudge; calm: starting.calm }
}
