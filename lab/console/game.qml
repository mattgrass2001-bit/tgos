// A stand-in for a game: a picture over the whole screen that moves all the time, and a window that can be closed. It says every second how many pictures it has drawn. LAB ONLY.
import QtQuick

Window {
    id: game
    property int drawn: 0
    visible: true
    visibility: Window.FullScreen
    title: "Lab game"
    color: "#7a2f1d"
    onClosing: Qt.quit()
    Rectangle { width: parent.width / 5; height: parent.height; color: "#f0a35c"; NumberAnimation on x { from: 0; to: 1500; duration: 3000; loops: Animation.Infinite } }
    Text { anchors.centerIn: parent; text: "LAB GAME"; color: "white"; font { pixelSize: 120; bold: true } }
    FrameAnimation { running: true; onTriggered: game.drawn++ }
    Timer { interval: 1000; repeat: true; running: true; onTriggered: console.warn("lab game drawn", game.drawn, game.active ? "in front" : "behind") }
}
