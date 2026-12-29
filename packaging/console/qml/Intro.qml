// The first window of console mode, there after a third of a second. It shows the ring while Main.qml is still being made, and gives way to it (tgos.console.app, show()).
import QtQuick
import QtQuick.Window

Window {
    id: intro
    property int pictures: 0
    visible: true
    visibility: Window.FullScreen
    width: 1920
    height: 1080
    color: "transparent"
    title: "TGOS"
    function next(): void { if (++pictures === 1) { Look.began = Date.now(); Look.intro = intro; dial.go() } else if (pictures === 4) { Qt.exit(100) } }        // it moves by itself now
    onFrameSwapped: if (pictures < 4) { next(); requestUpdate() }
    onClosing: close => close.accepted = pictures >= 4
    onVisibleChanged: if (!visible) { dial.end() }
    Dial { id: dial; anchors.fill: parent; word: qsTr("Console mode") }
    Timer { interval: 400; running: true; onTriggered: if (intro.pictures < 4) { if (!intro.pictures) { intro.next() } intro.pictures = 4; Qt.exit(100) } }        // no screen takes pictures, so nobody waits for them
}
