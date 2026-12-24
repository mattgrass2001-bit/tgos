// The window of the console mode. Everything is drawn on a sheet of 1920 by 1080 points that is scaled to the screen.
import QtQuick
import QtQuick.Window

Window {
    id: window
    readonly property string listFile: Qt.application.arguments.find(a => a.startsWith("list=file:"))?.slice(5) ?? ""
    property bool calm: false

    visible: true
    visibility: Window.FullScreen
    width: 1920
    height: 1080
    color: "#07090d"
    title: "TGOS"

    Item {
        id: sheet
        width: 1920
        height: 1080
        anchors.centerIn: parent
        scale: Math.min(window.width / 1920, window.height / 1080)
        focus: true

        Home { id: home; anchors.fill: parent; calm: window.calm; clock: now.text }

        Keys.onPressed: event => {
            event.accepted = true;
            if (event.key === Qt.Key_Left) { home.move(-1) }
            else if (event.key === Qt.Key_Right) { home.move(1) }
            else if (event.key === Qt.Key_Return && !event.isAutoRepeat) { home.held = true }
            else { event.accepted = false }
        }
        Keys.onReleased: event => { if (event.key === Qt.Key_Return && !event.isAutoRepeat) { home.held = false } }
    }
    Timer { id: now; property string text: write(); function write(): string { return new Date().toLocaleTimeString(Qt.locale("en_US"), "h:mm AP") } interval: 1000; repeat: true; running: true; onTriggered: text = write() }

    Component.onCompleted: {
        const ask = new XMLHttpRequest();
        ask.onreadystatechange = () => {
            if (ask.readyState !== XMLHttpRequest.DONE) { return }
            try { home.games = JSON.parse(ask.responseText) } catch (e) { home.games = [] }
            home.ready = true;
        };
        ask.open("GET", listFile);
        ask.send();
    }
}
