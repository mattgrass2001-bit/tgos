// The window of the console mode. Everything is drawn on a sheet of 1920 by 1080 points that is scaled to the screen.
import QtQuick
import QtQuick.Window

Window {
    id: window
    readonly property string listFile: Qt.application.arguments.find(a => a.startsWith("list=file:"))?.slice(5) ?? ""
    property bool calm: false
    property string page: "home"

    visible: true
    visibility: Window.FullScreen
    width: 1920
    height: 1080
    color: "#07090d"
    title: "TGOS"

    // one press of a direction, of A or of B, wherever it comes from
    function go(x: int, y: int): void { if (page === "library") { library.move(x, y) } else if (x) { home.move(x) } }
    function press(down: bool): void {
        const top = page === "library" ? library : home, was = top.held;
        top.held = down;
        if (was && !down && top === home && home.here?.page) { page = home.here.page }
    }
    function back(): void { library.held = home.held = false; page = "home" }

    Item {
        id: sheet
        width: 1920
        height: 1080
        anchors.centerIn: parent
        scale: Math.min(window.width / 1920, window.height / 1080)
        focus: true

        Home {
            id: home
            anchors.fill: parent
            calm: window.calm
            clock: now.text
            apps: [{ name: qsTr("Library"), about: qsTr("Every game you’ve installed"), image: Qt.resolvedUrl("library.svg").toString(), page: "library" }]
            onChosen: entry => { if (entry.page) { window.page = entry.page } }
            visible: opacity > 0
            opacity: 1 - open.value
            scale: 1 + 0.03 * open.value
        }
        Library {
            id: library
            anchors.fill: parent
            calm: window.calm
            clock: now.text
            games: home.games
            ready: home.ready
            visible: opacity > 0
            opacity: open.value
            scale: 0.97 + 0.03 * open.value
        }
        Spring { id: open; target: window.page === "library" ? 1 : 0; calm: window.calm }

        Keys.onPressed: event => {
            const way = { [Qt.Key_Left]: [-1, 0], [Qt.Key_Right]: [1, 0], [Qt.Key_Up]: [0, -1], [Qt.Key_Down]: [0, 1] }[event.key];
            event.accepted = true;
            if (way) { window.go(...way) }
            else if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter) { if (!event.isAutoRepeat) { window.press(true) } }
            else if (event.key === Qt.Key_Escape) { window.back() }
            else { event.accepted = false }
        }
        Keys.onReleased: event => { if ((event.key === Qt.Key_Return || event.key === Qt.Key_Enter) && !event.isAutoRepeat) { window.press(false) } }
    }
    Timer { id: now; property string text: write(); function write(): string { return new Date().toLocaleTimeString(Qt.locale("en_US"), "h:mm AP") } interval: 1000; repeat: true; running: true; onTriggered: text = write() }

    Component.onCompleted: {
        const ask = new XMLHttpRequest();
        ask.onreadystatechange = () => {
            if (ask.readyState !== XMLHttpRequest.DONE) { return }
            try {
                const list = JSON.parse(ask.responseText);
                home.games = list.games;
                library.unread = list.left_out.length > 0;
            } catch (e) { home.games = []; library.unread = true }
            home.ready = true;
        };
        ask.open("GET", listFile);
        ask.send();
    }
}
