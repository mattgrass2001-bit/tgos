// The window of the console mode. Everything is drawn on a sheet of 1920 by 1080 points that is scaled to the screen.
import QtQuick
import QtQuick.Window

Window {
    id: window
    property string me: "org.tgos.Console"
    readonly property string listFile: Qt.application.arguments.find(a => a.startsWith("list=file:"))?.slice(5) ?? ""
    property bool calm: calm_.item?.still ?? false
    property string page: "home"         // home, library, game, starting, settings
    property string from: "home"         // where the page of a game was opened
    property string over                 // what lies over the page: "", menu, power, change, quit, choice, typing, keep, notice
    property var running: null           // the game that was started last and has not closed; without KDE's list of windows it stays null, because nobody could say when it closed
    property real since: 0
    property bool visiting: false        // the center button brought us here from the game, so closing the menu leads back to it
    property bool trial: false           // for the tests: the way to the desktop does not end the program, and the power stays on
    property var wanted: null            // the game to start once the running one is quit
    readonly property var top: ({ menu: menu, power: power, change: change, quit: change, choice: choice, typing: typing, keep: keep, notice: notice }[over] ?? { library: library, game: game, starting: starting, settings: settings }[page] ?? home)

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
        else if (over === "keep") { kept(false) }
        else if (over === "notice") { told() }
        else if (over === "choice" || over === "typing") { over = "" }
        else if (over) { over = over !== "menu" && (over === "power" || !wanted) ? "menu" : "" }
        else if (page === "game") { page = from }
        else if (page === "settings") { if (!settings.back()) { page = "home" } }
        else if (page === "library") { page = "home" }
        else if (page === "starting") { if (!starting.opened) { running = null } page = "home" }      // nothing has opened yet: they can choose again
        else { home.refuse() }
    }
    function more(): void {
        release(false);
        if (over === "typing") { typing.add(" ") }
        else if (!over && (page === "home" || page === "library") && top.game) { game.game = top.game; from = page; page = "game" }
        else { top.refuse() }
    }
    function cross(): void { release(false); if (over === "typing") { typing.drop() } else if (over === "menu" && running) { choose("quit") } else { top.refuse() } }
    function center(): void {
        release(false);
        if (over === "menu") { back(); return }
        if (over === "keep") { keep.refuse(); return }
        visiting = !!running && !active;
        over = "menu";
        if (visiting) { requestActivate(); windows.item.front(true) }
    }

    // Starting goes through the address the launcher has registered with the system, as in the start menu: the game is never our child (INV-22).
    function play(entry): void {
        if (running && running.id === entry.id) { front(); return }
        if (running && !running.tool) { wanted = entry; over = "change"; return }
        const list = windows.item;
        list?.expect(entry.windows ?? null);
        starting.begin(entry, entry.open ? Qt.openUrlExternally(entry.open) : !!entry.tool);
        if (entry.tool && !entry.open) { host.ask("launch", { id: entry.id }, answer => { if (answer.error && starting.game === entry && !starting.opened) { starting.begin(entry, false); running = null } }) }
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
        if (next) { play(next) } else { read() }
    }
    function choose(what: string): void {
        const pc = trial ? null : session.item;
        const act = {
            close: () => { if (running) { front() } else { over = "" } }, cancel: back,
            home: () => { over = ""; visiting = false; page = "home" }, library: () => { over = ""; visiting = false; page = "library" }, settings: () => { over = ""; visiting = false; page = "settings" }, desktop: () => { if (!trial) { Qt.quit() } },
            quit: () => { wanted = null; over = "change" }, end: () => { over = "quit"; windows.item?.quit() },
            power: () => over = "power", sleep: () => { over = ""; pc?.suspend() }, restart: () => pc?.requestReboot(), off: () => pc?.requestShutdown() }[what];
        if (act) { act() } else { top.refuse() }
    }

    // What the settings and the way to new games ask of the window
    readonly property alias asks: host
    QtObject {
        id: host
        property var kept: null
        function ask(what: string, value: var, done: var): void { if (service.item) { service.item.ask(what, value, done) } else { done({ error: "no service" }) } }
        function choose(title: string, options: var): void { choice.request = { title: title, options: options }; window.over = "choice" }
        function type(request: var, done: var): void { typing.request = request; typing.done = done; window.over = "typing" }
        function say(words: string, icon: string): void { toast.say(words, icon) }
        function keep(done: var): void { kept = done; keep.seconds = 14; window.over = "keep" }
        function power(): void { window.over = "power" }
        function desktop(): void { window.choose("desktop") }
    }
    function kept(is: bool): void { const done = host.kept; host.kept = null; over = ""; if (done) { done(is) } }
    function shop(): void {
        host.ask("launchers", {}, answer => {
            const all = (answer.launchers ?? []).map(l => Object.assign({ tool: true, store: "" }, l));
            if (!all.length) { host.say(qsTr("Get Steam on the desktop first."), "monitor") }
            else if (all.length === 1) { play(all[0]) }
            else { host.choose(qsTr("Get games"), all.map(l => ({ text: l.name, about: l.about, what: () => play(l) }))) }
        });
    }
    property string list_                // the list of games as it was read last, so that the same one changes nothing on the screen
    function read(): void { if (!listFile) { host.ask("games", {}, take) } }
    function take(list: var): void {
        const text = JSON.stringify(list), at = home.here;
        if (text === list_) { return }
        if (list.games) {
            home.games = list.games;
            const to = at ? home.row.findIndex(g => at.id ? g.id === at.id : g.page === at.page) : 0;
            home.index = !at && !list.games.length ? 1 : Math.max(0, to);          // no game yet: on the way to get one
        }
        list_ = text;
        library.unread = !list.games || list.left_out.length > 0;
        home.ready = true;
    }
    Connections {
        target: windows.item
        function onPlayingChanged(): void {
            if (windows.item.playing) { starting.opened = true; window.running = window.running ?? starting.game }
            else if (window.running) { window.ended() }
        }
    }
    Connections {                        // a new window of the game belongs in front. KWin does that itself when the start carried the press of the button along, and not every launcher hands it on
        target: windows.item
        function onOpened(): void { if (window.page === "starting" && !window.over) { ahead.restart() } }
    }
    Timer { id: ahead; interval: 500; onTriggered: if (window.active && window.page === "starting" && !window.over) { windows.item.front(false) } }
    readonly property var news: notices.item?.waiting[0] ?? null           // a notice waits until nothing else asks for an answer and no game is about to open
    Timer { interval: 400; running: window.active && !!window.news && !window.over && !window.pressed && window.page !== "starting"; onTriggered: { notice.since = Date.now(); notice.title = window.news.title; notice.text = window.news.text; window.over = "notice" } }
    onNewsChanged: if (over === "notice") { over = "" }       // told, or taken back by whoever sent it. The next one opens on its own
    function told(): void { if (Date.now() - notice.since < 600) { notice.refuse() } else { over = ""; notices.item?.told() } }      // a press that was meant for what was there before does not count
    readonly property alias windowsItem: windows.item
    readonly property alias noticesItem: notices.item
    Loader { id: windows; source: "Windows.qml"; onLoaded: item.me = window.me }
    Loader { id: calm_; source: "Calm.qml" }
    Loader { id: service; source: "Service.qml"; onLoaded: window.read() }
    Connections { target: service.item; function onWanted(): void { window.requestActivate(); windows.item?.front(true) } }
    Loader { id: sound; source: "Sound.qml" }
    Loader { id: notices; source: "Notices.qml" }
    Binding { target: notices.item; property: "front"; value: window.active; when: !!notices.item }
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
    onActiveChanged: if (!active) { release(false) } else if (home.ready) { read() }
    readonly property bool weak: (pad.item?.charge ?? -1) >= 0 && pad.item.charge <= 15
    onWeakChanged: if (weak) { toast.say(qsTr("Your controller’s battery is low."), "battery-low") }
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
            apps: [{ name: qsTr("Library"), about: qsTr("Every game you’ve installed"), image: Qt.resolvedUrl("library.svg").toString(), page: "library" },
                { name: qsTr("Get games"), about: qsTr("Open a store"), image: Qt.resolvedUrl("store.svg").toString(), page: "store" },
                { name: qsTr("Settings"), about: qsTr("Wi-Fi, controllers, sound and your TV"), image: Qt.resolvedUrl("settings.svg").toString(), page: "settings" }]
            onChosen: entry => { if (entry.page === "store") { window.shop() } else if (entry.page) { window.page = entry.page } else { window.play(entry) } }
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
            opacity: Math.max(open.value, warm.running ? 0.004 : 0)
            scale: 0.97 + 0.03 * open.value
            Timer { id: early; interval: 900; running: home.ready && home.games.length > 0; onTriggered: if (window.page === "home") { warm.start() } }
            Timer { id: warm; interval: 250 }            // drawn once where nobody sees it, while nothing moves, so that opening it for the first time doesn't have to make forty covers at once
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
        Settings {
            id: settings
            anchors.fill: parent
            calm: window.calm
            clock: now.text
            host: host
            open: window.page === "settings"
            visible: opacity > 0
            opacity: into.value
            scale: 0.97 + 0.03 * into.value
            Spring { id: into; target: settings.open ? 1 : 0; calm: window.calm }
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
        Choice { id: choice; anchors.fill: parent; calm: window.calm; open: window.over === "choice"; onChosen: what => { window.over = ""; what() } }
        Typing { id: typing; property var done: null; anchors.fill: parent; calm: window.calm; open: window.over === "typing"; onChosen: text => { window.over = ""; done(text) } }
        Question {                       // nobody has to answer: the old picture comes back by itself
            id: keep
            property int seconds: 0
            anchors.fill: parent
            calm: window.calm
            open: window.over === "keep"
            title: qsTr("Can you see this?")
            text: qsTr("If not, wait. The old picture comes back in %1.").arg(seconds)
            answers: [{ text: qsTr("Go back"), icon: "rotate-ccw", what: "back" }, { text: qsTr("Keep it"), icon: "check", what: "keep" }]
            onChosen: what => window.kept(what === "keep")
            Timer { interval: 1000; repeat: true; running: keep.open; onTriggered: if (--keep.seconds <= 0) { window.kept(false) } }
        }
        Question {
            id: notice
            property real since: 0
            anchors.fill: parent
            calm: window.calm
            open: window.over === "notice"
            answers: [{ text: qsTr("OK"), icon: "check", what: "ok" }]
            onChosen: window.told()
        }
        Toast { id: toast; calm: window.calm }

        Keys.onPressed: event => {
            if (window.over === "typing" && ![Qt.Key_Left, Qt.Key_Right, Qt.Key_Up, Qt.Key_Down, Qt.Key_Escape, Qt.Key_Home].includes(event.key)) {      // a real keyboard
                event.accepted = true;
                if (event.key === Qt.Key_Backspace) { typing.drop() } else if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter) { if (!event.isAutoRepeat) { typing.finish() } } else if (event.text >= " ") { typing.add(event.text) }
                return;
            }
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

    Component.onCompleted: {             // "list=file:…" on the command line: a list for the tests instead of this PC's
        if (!listFile) { if (!service.item) { take({}) } return }
        const ask = new XMLHttpRequest();
        ask.onreadystatechange = () => { if (ask.readyState === XMLHttpRequest.DONE) { let list = {}; try { list = JSON.parse(ask.responseText) } catch (e) { } window.take(list) } };
        ask.open("GET", listFile);
        ask.send();
    }
}
