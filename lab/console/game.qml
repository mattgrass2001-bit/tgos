// A stand-in for a game: a picture over the whole screen that moves all the time, and a window that can be closed. It says every second how many pictures it has drawn, whether it is in front, and its name. LAB ONLY.
// "small": a program's window that does not fill the screen. "stubborn": it hangs, and does not close when it is asked to.
// "shy": it leaves the full screen and gets small as soon as it isn't the window in use anymore, and stays like that, as some games do.
import QtQuick

Window {
    id: game
    property int drawn: 0
    visible: true
    width: 700
    height: 400
    visibility: Qt.application.arguments.includes("small") ? Window.Windowed : Window.FullScreen
    title: "Lab game"
    color: "#7a2f1d"
    onClosing: close => { if (Qt.application.arguments.includes("stubborn")) { close.accepted = false } else { Qt.quit() } }
    onActiveChanged: if (!active && Qt.application.arguments.includes("shy") && visibility === Window.FullScreen) { console.warn("lab game leaves the full screen"); visibility = Window.Windowed }
    Rectangle { width: parent.width / 5; height: parent.height; color: "#f0a35c"; NumberAnimation on x { from: 0; to: 1500; duration: 3000; loops: Animation.Infinite } }
    Text { anchors.centerIn: parent; text: Qt.application.arguments[0].toUpperCase(); color: "white"; font { pixelSize: Math.min(120, game.width / 8); bold: true } }
    FrameAnimation { running: true; onTriggered: game.drawn++ }
    Timer { interval: 1000; repeat: true; running: true; onTriggered: console.warn("lab game drawn", game.drawn, game.active ? "front" : "behind", Qt.application.arguments[0]) }
}
