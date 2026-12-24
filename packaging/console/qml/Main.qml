// The window of the console mode. Everything is drawn on a sheet of 1920 by 1080 points that is scaled to the screen.
import QtQuick
import QtQuick.Window

Window {
    id: window
    property string me: "org.tgos.Console"
    readonly property string listFile: Qt.application.arguments.find(a => a.startsWith("list=file:"))?.slice(5) ?? ""
    property bool calm: false
    property string page: "home"         // home, library, game, starting
    property string from: "home"         // where the page of a game was opened
    property string over                 // what lies over the page: "", menu, power, change
    property var running: null           // the game that was started last and has not closed; without KDE's list of windows it stays null, because nobody could say when it closed
    property real since: 0
    property bool visiting: false        // the center button brought us here from the game, so closing the menu leads back to it
    property bool trial: false           // for the tests: the way to the desktop does not end the program
    property var wanted: null            // the game to start once the running one is quit
    readonly property var top: over === "menu" ? menu : over === "power" ? power : over === "change" || over === "quit" ? change : page === "library" ? library : page === "game" ? game : page === "starting" ? starting : home

    visible: true
    visibility: Window.FullScreen
    width: 1920
    height: 1080
    color: "#07090d"
    title: "TGOS"

    // One press of a direction or of a button, wherever it comes from: a key, a controller. A button counts when it is let go where it was pressed.
    property var pressed: null
    function go(x: int, y: int): void { release(false); top.move(x, y) }
    function press(down: bool): void { if (down) { release(false); pressed = top; pressed.held = true } else { release(true) } }
    function release(counts: bool): void {
        const was = pressed;
        pressed = null;
        if (was) { was.held = false; if (counts && was === top) { was.act() } }
    }
    function back(): void {
        release(false);
        if (over === "menu" && visiting) { front() }
        else if (over) { over = over !== "menu" && (over === "power" || !wanted) ? "menu" : "" }
        else if (page === "game") { page = from }
        else if (page === "library") { page = "home" }
        else if (page === "starting") { if (!starting.opened) { running = null } page = "home" }      // nothing has opened yet: they can choose again
        else { home.move(0, 1) }
    }
    function more(): void {
        release(false);
        if (!over && (page === "home" || page === "library") && top.game) { game.game = top.game; from = page; page = "game" } else { top.move(0, 1) }
    }
    function cross(): void { release(false); if (over === "menu" && running) { choose("quit") } else { top.move(1, 0) } }
    function center(): void {
        release(false);
        if (over === "menu") { back(); return }
        visiting = !!running && !active;
        over = "menu";
        if (visiting) { requestActivate(); windows.item.front(true) }
    }

    // Starting goes through the address the launcher has registered with the system, as in the start menu: the game is never our child (INV-22).
    function play(entry): void {
        if (running && running.id === entry.id) { front(); return }
        if (running) { wanted = entry; over = "change"; return }
        const list = windows.item;
        list?.expect();
        starting.begin(entry, !!entry.open && Qt.openUrlExternally(entry.open));
        page = "starting";
        if (list?.there && !starting.failed) { running = entry; since = Date.now() }
    }
    function front(): void { over = ""; visiting = false; page = "starting"; windows.item?.front(false) }
    function ended(): void {             // the game has closed: the home screen is there, on the game
        const next = over === "quit" ? wanted : null, at = home.row.findIndex(g => g.id === running.id);
        running = wanted = null;
        visiting = false;
        if (over === "change" || over === "quit") { over = "" }
        page = "home";
        if (at >= 0) { home.index = at }
        requestActivate();
        windows.item?.front(true);
        if (next) { play(next) }
    }
    function choose(what: string): void {
        const act = {
            close: () => { if (running) { front() } else { over = "" } }, cancel: back,
            home: () => { over = ""; visiting = false; page = "home" }, library: () => { over = ""; visiting = false; page = "library" }, desktop: () => { if (!trial) { Qt.quit() } },
            quit: () => { wanted = null; over = "change" }, end: () => { over = "quit"; windows.item?.quit() },
            power: () => over = "power", sleep: () => { over = ""; session.item?.suspend() }, restart: () => session.item?.requestReboot(), off: () => session.item?.requestShutdown() }[what];
        if (act) { act() } else { top.move(1, 0) }
    }
    Connections {
        target: windows.item
        function onPlayingChanged(): void {
            if (windows.item.playing) { starting.opened = true; window.running = window.running ?? starting.game }
            else if (window.running) { window.ended() }
        }
    }
    readonly property alias windowsItem: windows.item
    Loader { id: windows; source: "Windows.qml"; onLoaded: item.me = window.me }
    Loader { id: sound; source: "Sound.qml" }
    Loader { id: pad; source: "Pad.qml" }
    Binding { target: pad.item; property: "all"; value: window.active; when: !!pad.item }
    Connections {
        target: pad.item
        function onGo(x: int, y: int): void { if (window.active) { window.go(x, y) } }
        function onPress(down: bool): void { if (window.active) { window.press(down) } }
        function onKey(what: string): void {
            if (what === "center") { window.center() }
            else if (window.active) {
                const act = { back: window.back, more: window.more, drop: () => window.release(false), x: window.cross }[what];       // "{...}[what]?.()" crashes Qt 6.12.1's compiler
                if (act) { act() }
            }
        }
    }
    onActiveChanged: if (!active) { release(false) }
    Loader { id: session; source: "Session.qml" }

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
            running: window.running?.id ?? ""
            battery: pad.item?.charge >= 0 ? pad.item.charge + "%" : ""
            apps: [{ name: qsTr("Library"), about: qsTr("Every game you’ve installed"), image: Qt.resolvedUrl("library.svg").toString(), page: "library" }]
            onChosen: entry => { if (entry.page) { window.page = entry.page } else { window.play(entry) } }
            visible: opacity > 0
            opacity: 1 - away.value
            scale: 1 + 0.03 * away.value
            Spring { id: away; target: window.page === "home" ? 0 : 1; calm: window.calm }
        }
        Library {
            id: library
            anchors.fill: parent
            calm: window.calm
            clock: now.text
            games: home.games
            ready: home.ready
            onChosen: entry => { game.game = entry; window.from = "library"; window.page = "game" }
            visible: opacity > 0
            opacity: open.value
            scale: 0.97 + 0.03 * open.value
            Spring { id: open; target: window.page === "library" ? 1 : 0; calm: window.calm }
        }
        GamePage {
            id: game
            anchors.fill: parent
            calm: window.calm
            clock: now.text
            running: !!game.game && window.running?.id === game.game.id
            onChosen: entry => window.play(entry)
            visible: opacity > 0
            opacity: shown.value
            Spring { id: shown; target: window.page === "game" ? 1 : 0; calm: window.calm }
        }
        Starting {
            id: starting
            anchors.fill: parent
            calm: window.calm
            visible: opacity > 0
            opacity: begun.value
            Spring { id: begun; target: window.page === "starting" ? 1 : 0; calm: window.calm }
        }
        Menu {
            id: menu
            anchors.fill: parent
            calm: window.calm
            open: window.over === "menu"
            clock: now.text
            battery: pad.item?.charge >= 0 ? pad.item.charge + "%" : ""
            game: window.running
            minutes: window.running ? (now.time - window.since) / 60000 : 0
            sound: sound.item
            onChosen: what => window.choose(what)
        }
        Question {
            id: power
            anchors.fill: parent
            calm: window.calm
            open: window.over === "power"
            title: window.running ? qsTr("%1 is still running").arg(window.running.name) : qsTr("Power")
            text: window.running ? qsTr("Turning off or restarting quits it. Save first.") : ""
            answers: [{ text: qsTr("Sleep"), icon: "moon", what: "sleep" }, { text: qsTr("Turn off"), icon: "power", what: "off" }, { text: qsTr("Restart"), icon: "rotate-ccw", what: "restart" }, { text: qsTr("Cancel"), icon: "x", what: "cancel" }]
            onChosen: what => window.choose(what)
        }
        Question {
            id: change
            readonly property bool closing: window.over === "quit"
            anchors.fill: parent
            calm: window.calm
            open: window.over === "change" || closing
            title: !window.running ? "" : closing ? qsTr("Quitting %1…").arg(window.running.name) : window.wanted ? qsTr("%1 is still running").arg(window.running.name) : qsTr("Quit %1?").arg(window.running.name)
            text: closing ? qsTr("If it asks something, go to the game and answer.") : window.wanted ? qsTr("Quit it to start %1? Save first.").arg(window.wanted.name) : qsTr("Save first.")
            answers: [{ text: closing ? qsTr("Go to the game") : qsTr("Keep playing"), icon: "play", what: "close" }].concat(closing ? [] : [{ text: qsTr("Quit game"), icon: "x", what: "end" }])
            onChosen: what => window.choose(what)
        }

        Keys.onPressed: event => {
            const way = { [Qt.Key_Left]: [-1, 0], [Qt.Key_Right]: [1, 0], [Qt.Key_Up]: [0, -1], [Qt.Key_Down]: [0, 1] }[event.key];
            const act = { [Qt.Key_Escape]: window.back, [Qt.Key_Backspace]: window.back, [Qt.Key_Y]: window.more, [Qt.Key_X]: window.cross, [Qt.Key_Home]: window.center, [Qt.Key_M]: window.center }[event.key];
            event.accepted = true;
            if (way) { window.go(...way) }
            else if (event.isAutoRepeat) { }
            else if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter || event.key === Qt.Key_Space) { window.press(true) }
            else if (act) { act() }
            else { event.accepted = false }
        }
        Keys.onReleased: event => { if ([Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space].includes(event.key) && !event.isAutoRepeat) { window.press(false) } }
    }
    Timer { id: now; property real time: Date.now(); readonly property string text: new Date(time).toLocaleTimeString(Qt.locale("en_US"), "h:mm AP"); interval: 1000; repeat: true; running: window.active; triggeredOnStart: true; onTriggered: time = Date.now() }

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
