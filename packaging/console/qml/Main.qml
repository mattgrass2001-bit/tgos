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
    property string over                 // what lies over the page: "", menu, switch, power, change, quit, sure, choice, typing, keep, notice, leaving
    property var running: null           // what was started last and has not closed; without KDE's list of windows it stays null, because nobody could say when it closed
    property var store: null             // the store in which the running game was started: it is there again when the game has closed
    property real since: 0
    property bool visiting: false        // the center button brought us here from another window, so closing the menu leads back to it
    property string last                 // that window
    property bool trial: false           // for the tests: the way to the desktop does not end the program, and the power stays on
    property var wanted: null            // the game to start once the running one is quit
    readonly property bool there: starting.opened         // a window of the running game is there
    readonly property var top: ({ menu: menu, switch: switcher, power: power, change: change, quit: change, sure: sure, choice: choice, typing: typing, keep: keep, notice: notice, leaving: leaving }[over] ?? { library: library, game: game, starting: starting, settings: settings }[page] ?? home)

    visible: true
    visibility: again === "game" ? Window.Minimized : Window.FullScreen
    width: 1920
    height: 1080
    color: "transparent"                 // `ground` is what hides whatever lies behind
    title: "TGOS"

    // Another program is in front, or was when the menu was opened over it: no page of ours shows. The menu, what is open and every question lie over that program, and it stays in sight.
    // Behind a window that fills the screen KWin asks for no picture. So ours draws itself empty as soon as it is covered, and nothing else can flash up when it comes to the front.
    readonly property var foremost: windows.item?.foremost ?? null
    // Over a game that is the window in use nothing of ours takes its place, because many a game leaves the full screen then. The menu and all that is opened from it move into a window of their own (Over.qml), and
    // this one stays behind the game, as plain ground for one that has become smaller. The service holds the controller meanwhile, so the game doesn't hear what is pressed.
    property bool floats: false
    property bool fades: false           // and what lay over it is on its way out
    readonly property bool ours: active || floats        // the buttons are for us
    readonly property bool airy: glass || floats || fades
    function reach(): void {             // whatever was just put in `over` lies over the window in use from here on
        const list = windows.item;
        sinks.stop();
        if (floats) { return }
        if (!active && !lifts && pad.item?.alone && lid.item && stage === 3 && visiting && under && under === list.foremost && !list.wants(under) && (under.fills || list.game(under))) { floats = true; fades = false } else { fades = false; if (!active && under) { console.info("over a program, in our own window: " + (pad.item?.alone ? "it isn't a game in full screen" : "the controller can't be held")) } rise() }
    }
    function sink(): void { fades = true; floats = false; sinks.restart() }          // back to the game, which never was away. In this order, or the window would go for a moment
    function land(): void {              // our own pages come: this window is in front now, and has everything again as soon as it is
        if (!visiting) { clear = false; under = null }
        up();
        lands.restart();
    }
    readonly property bool strange: active || (windows.item?.foremost?.win ?? "") !== last         // something else is in front meanwhile: another window has opened, or the game has closed
    onStrangeChanged: if (strange && (floats || fades)) { floats = fades = false }
    // Something that needs this window in front after all: a page of ours, the question before the PC turns off, a text that somebody may type on a real keyboard, and the end of the last controller, because only the keyboard is left then
    readonly property bool grounds: floats && (!visiting || over === "leaving" || over === "typing" || !pad.item?.here)
    onGroundsChanged: if (grounds) { Qt.callLater(() => { if (grounds) { land() } }) }
    onFloatsChanged: { settle(); if (!floats) { lands.stop() } console.info(floats ? "over the game, with the controller" : "no longer over the game") }
    Timer { id: sinks; interval: Look.quick * 1000 + 200; onTriggered: window.fades = false }
    Timer { id: lands; interval: 700; onTriggered: window.floats = false }         // KWin has let nobody in
    readonly property bool covered: !ours && !!foremost && windows.item.shows(foremost) && (page !== "starting" || foremost.whole)
    property bool clear: false
    property var under: null             // the window that the menu was opened over
    property bool yields: false          // that window is about to be in front again
    property bool turns: false           // the page of the game takes the place of the home screen once the game is in front and nobody sees it
    property string beneath              // the page that was there when the settings were opened over a program
    readonly property bool laid: page === "settings" && beneath !== "" && visiting           // the settings lie over that program, as the menu does
    onLaidChanged: if (!laid && page === "settings") { settings.laid = false; settle(); Qt.callLater(() => beneath = "") }          // it has closed meanwhile, and they are a page like any other
    readonly property bool asking: !ours && !lifts && !!foremost && windows.item.wants(foremost)         // a program wants an answer, in a small window of its own: that alone has the buttons now
    readonly property var through: under ?? (asking ? below() : null)
    readonly property bool glass: clear && (active || lifts || !foremost || asking ? !!through && windows.item.shown.includes(through) && !through.low && !windows.item.bare(through) : foremost.whole)       // a game may put itself away as soon as something lies over it
    readonly property bool behind: clear && !ours && !fades
    readonly property string face: behind ? "" : over       // so what lies over the page moves in when it can be seen, and is gone at once when it can't
    readonly property bool still: calm || behind
    property bool lifts: false           // on its way to the front, as soon as it is empty
    property bool empty: false           // the last picture that was drawn had nothing in it
    property bool next: false            // and the one that is being drawn
    onAfterAnimating: next = glass && behind
    readonly property alias sheets: pages
    readonly property alias floors: ground
    // One rule for everything that is opened over a program, also from there on: as long as somebody is `visiting`, no page of ours shows, and when nothing lies over that program anymore, it is in front again.
    onCoveredChanged: { settle(); if (covered && windows.item.awaited) { windows.item.awaited = null } }          // it was open already, and has only come to the front
    onVisitingChanged: settle()
    readonly property bool lost: visiting && over === "quit" && !(under && windows.item.shown.includes(under))       // the game under the question has closed
    onLostChanged: if (lost) { Qt.callLater(() => { if (lost) { visiting = clear = false; under = null } }) }
    function returns(): void { if (visiting && !over && !laid && ours && !yields) { over = "menu"; back() } }
    function settle(): void { if (covered) { clear = true; yields = false; if (turns) { Qt.callLater(turn) } } else if (over) { yields = false } else if (active && !yields && !visiting) { clear = false; under = null } }
    function turn(): void { if (turns && covered) { page = "starting" } }
    function rise(): void { if (active || !clear || empty) { up() } else { lifts = true; soon.restart() } }
    function up(): void { lifts = false; soon.stop(); requestActivate(); windows.item?.front() }
    function yieldTo(): void { if (floats) { sink(); return } yields = clear; if (yields) { given.restart() } }
    Timer { id: soon; interval: 80; onTriggered: window.up() }
    Timer { id: given; interval: 700; onTriggered: { window.yields = false; window.settle() } }          // it didn't come

    // From the desktop: the ring of the first window (Intro.qml) goes on in ours, on top of the home screen, and opens. Ours can't be seen until KWin has let it in and everything in it was drawn once.
    property int stage: Look.intro ? 0 : 3               // 0: not to be seen, 1: the ring lies over the home screen, 2: it opens, 3: it is gone
    property real settles: stage === 3 ? 1 : 0
    transientParent: stage < 2 ? Look.intro : null       // so KWin keeps the bar of the desktop below both of them
    Timer { interval: 200; running: window.stage === 0 && window.drawn && !window.calm; onTriggered: { ring.item?.go(); window.stage = 1; opens.interval = Math.max(500, Look.lit + Look.began - Date.now()); opens.start() } }
    Timer { id: opens; onTriggered: window.unveil() }
    function unveil(): void { opens.stop(); stage = 2; Look.intro?.close(); Look.intro = null; settling.start() }
    function early(): bool { const is = stage < 2; if (is && drawn) { unveil() } return is }                 // a press while there is nothing to press yet: the ring opens at once
    Timer { interval: 1; running: window.stage < 3 && window.calm; onTriggered: { opens.stop(); window.stage = 3; Look.intro?.close(); Look.intro = null } }
    NumberAnimation { id: settling; target: window; property: "settles"; from: 0; to: 1; duration: Look.settled; easing.type: Easing.OutCubic; onFinished: window.stage = 3 }
    readonly property bool homeward: going === "desktop" && !calm            // the ring on the way back

    // One press of a direction or of a button, wherever it comes from: a key, a controller. A button counts when it is let go where it was pressed.
    property var pressed: null
    function go(x: int, y: int): void { release(false); if (!yields && !early()) { top.move(x, y) } }
    function roll(by: int): void { top.flat ? go(by, 0) : go(0, by) }          // the wheel of the mouse
    function undo(): void { if (!yields && !early()) { back() } }               // its right button
    function press(down: bool): void {
        if (yields || early()) { return }
        if (down && Date.now() - closed < 1000) { closed = Date.now(); top.refuse(); return }       // it was meant for the game that has just closed, and so is the next one right after it
        if (down) { release(false); pressed = top; pressed.held = true } else { release(true) }
    }
    property real closed: 0              // when a game closed on its own
    function release(counts: bool): void {
        const was = pressed;
        pressed = null;
        if (was) { was.held = false; if (counts && was === top) { was.act() } }
    }
    function back(): void {
        release(false);
        if (over === "switch" && switcher.fromMenu) { switcher.fromMenu = false; over = "menu" }
        else if ((over === "menu" || over === "switch") && visiting) { yieldTo(); over = ""; visiting = false; if (fades) { return } if (!windows.item.back(last) && !(under && windows.item.back(under.win)) && running) { front() } }
        else if (over === "keep") { kept(false) }
        else if (over === "notice") { if (reading) { choose("notes") } else { told() } }
        else if (over === "leaving") { if (leaving.long) { asked = false; over = "" } else { leaving.refuse() } }
        else if (over === "sure") { sure.chosen("stay") }
        else if (over === "choice") { over = choice.request.up ?? "" }
        else if (over === "typing") { over = "" }
        else if (over === "change" && switcher.resume && !wanted) { over = "switch" }
        else if (over) { over = over !== "menu" && over !== "switch" && (over === "power" || !wanted) ? "menu" : "" }
        else if (page === "game") { page = from }
        else if (page === "settings") { if (settings.back()) { return } if (laid) { over = "menu"; lift() } else { page = "home" } }
        else if (page === "library") { page = "home" }
        else if (page === "starting") { if (starting.gaveUp) { drop() } page = "home" }
        else { home.refuse() }
    }
    function lift(): void { const was = beneath; page = was; beneath = "" }          // the settings go, and what they lay over stays
    function more(): void {
        release(false);
        if (over === "typing") { typing.add(" ") }
        else if (!over && (page === "home" || page === "library") && top.game) { game.game = top.game; from = page; page = "game" }
        else { top.refuse() }
    }
    function cross(): void { release(false); if (over === "typing") { typing.drop() } else if (over === "menu" && running) { choose("quit") } else if (over === "switch") { switcher.close() } else { top.refuse() } }
    function begin(): void { release(false); if (over === "typing") { typing.finish() } else if (!over || over === "menu" || over === "switch") { center() } else { top.refuse() } }        // Start
    function stays(): bool {             // it stays until it has its answer
        release(false);
        if (over !== "keep" && over !== "leaving" && over !== "typing" && !(over === "sure" && sure.request.held)) { return false }
        if (ours) { top.refuse() } else { rise() }
        return true;
    }
    function below(): var { return clear ? windows.item.shown.find(w => !windows.item.wants(w) && !w.low) ?? null : null }        // the program that a question of somebody else lies over
    function center(): void {
        if (stays()) { return }
        if (visiting && (ours || lifts)) { switcher.fromMenu = false; over = "menu"; if (laid) { lift() } back(); return }          // whatever lies over the program goes, and it is in front again
        if (ours || lifts) { switcher.fromMenu = false; if (over === "menu" || over === "switch") { back() } else { visiting = false; over = "menu" } return }
        const list = windows.item, seen = list?.active();
        visiting = !!seen && seen.name !== list.mine && (!list.system.includes(seen.name) || list.wants(seen));         // while ours opens, KDE says so before Qt does
        under = !visiting ? null : list.wants(seen) ? below() : seen;
        if (visiting && list.wants(seen)) { last = seen.win }
        else if (visiting) {
            last = seen.win;
            if (!list.its().includes(seen) && (!running || !list.launchers.includes(seen.name) && (!there || list.game(seen)))) { adopt(seen) }     // somebody opened it on the desktop, or in a store
        }
        over = "menu";
        reach();
    }
    // The center button is held: what is open, side by side
    function tasks(): void {
        if (stays()) { return }
        const list = windows.item;
        if (!list?.there) { center(); return }                    // without KDE's list nobody knows what is open
        if ((ours || lifts) && over === "switch") { switcher.fromMenu = false; back(); return }
        if (laid) { over = "menu"; lift() }
        if (!ours) { const seen = list.active(); visiting = !!seen && seen.name !== list.mine && (!list.system.includes(seen.name) || list.wants(seen)); last = seen?.win ?? ""; under = !visiting ? null : list.wants(seen) ? below() : seen } else if (over !== "menu") { visiting = false }
        look();
        switcher.start(false);
        over = "switch";
        reach();
    }
    function card(w: var): var {
        const list = windows.item, its = !!running && !running.tool && list.its().includes(w), game = its ? running : known(w), name = game?.name ?? list.called(w), title = w.model.display ?? "";
        if (list.wants(w)) { return { key: w.win, name: title || name, image: "", icon: w.model.decoration ?? null, below: qsTr("Waiting for an answer") } }
        return { key: w.win, name: name, image: game ? game.wide || game.hero || game.tall || "" : "", icon: game ? null : w.model.decoration ?? null,
            below: its ? there && since ? When.playing((Date.now() - since) / 60000) : qsTr("Running") : game || list.game(w) || list.launchers.includes(w.name) ? title === name ? "" : title : qsTr("Needs a mouse") + (title && title !== name ? " · " + title : "") };
    }
    // Programs without a window at the moment, which the desktop has in its tray
    property var hidden: []
    readonly property var tray: { const list = windows.item, open = list?.shown ?? []; return hidden.filter(t => !open.some(w => w.pid === t.pid || !!t.unit && w.unit === t.unit || list.called(w) === t.name)).map(t => ({ key: "tray:" + t.id, name: t.name, below: qsTr("In the background"), image: "", icon: t.icon, tray: true })) }
    function look(): void { windows.item.look(); hidden = []; host.ask("tray", {}, answer => hidden = answer.tray ?? []) }
    function wake(key: string): void {
        const name = tray.find(t => t.key === key)?.name;
        if (!name) { switcher.refuse(); return }
        const failed = () => host.say(qsTr("%1 didn’t open.").arg(name), "circle-alert");
        over = "";
        visiting = switcher.fromMenu = false;
        host.say(qsTr("Opening %1…").arg(name), "gallery-horizontal");
        windows.item.wait(failed);
        host.ask("wake", { id: key.slice(5) }, answer => { if (answer.error && windows.item.awaited) { windows.item.awaited = null; failed() } });
    }
    function goTo(key: string): void {
        if (key.startsWith("tray:")) { wake(key); return }
        const list = windows.item, w = list.of(w => w.win === key)[0], stays = floats && w === under, its = !!w && !!running && list.its().includes(w);
        if (key === "desktop") { switcher.resume = true; host.desktop(() => over = "switch"); return }
        if (key !== "home" && !w) { switcher.refuse(); return }
        if (floats && w && !stays) { list.front() }              // this window comes between the two, or the game would lie behind the other program
        if (w && list.wants(w)) { if (clear) { yieldTo() } } else if (w) { clear = true; under = w === under ? under : null; yieldTo() }        // no page of ours comes between the list and that window
        over = "";
        visiting = switcher.fromMenu = false;
        page = its ? "starting" : key === "home" || page === "starting" ? "home" : page;             // where somebody is when that window closes
        if (w && !stays) { list.back(key) }
    }
    function shut(key: string): void {
        const list = windows.item, w = list.of(w => w.win === key)[0];
        if (!w) { switcher.refuse(); return }
        if (running && !running.tool && list.its().includes(w)) { choose("quit"); switcher.resume = true; return }
        if (!list.silent(w)) { switcher.waits(key); list.shut(key); return }
        switcher.resume = true;
        host.question({ title: qsTr("Quit %1?").arg(card(w).name), text: qsTr("Save first."), stay: qsTr("Keep it open"), go: list.game(w) ? qsTr("Quit game") : qsTr("Quit"), icon: "x" }, () => { switcher.waits(key); over = "switch"; list.shut(key) }, () => over = "switch");
    }
    function known(w: var): var {        // the game in the library that this window belongs to
        const list = windows.item, number = list.number(w), title = plain(w.model.display);
        if (number) { return home.games.find(g => g.id === "steam:" + number) ?? null }
        if (list.nobodys(w)) { return null }
        return home.games.filter(g => { const from = list.houses[g.id.split(":")[0]]; return from?.unit.test(w.unit ?? "") && plain(g.name) && title.includes(plain(g.name)) }).sort((a, b) => b.name.length - a.name.length)[0] ?? null;
    }
    function adopt(seen: var): void {
        const list = windows.item, house = Object.keys(list.houses).find(h => list.houses[h].names.includes(seen.name));
        store = running = null;
        starting.begin(known(seen) ?? { id: house ?? "window:" + seen.name, name: list.called(seen), store: "", tool: !!house || !list.game(seen) });
        list.adopt(seen);
        starting.opened = true;
        running = starting.game;
        since = 0;                       // nobody saw it start
    }

    // A game that is open and that nobody follows, for example one that opened after another was chosen in its place: it is the running one as soon as nothing else is
    function plain(title: string): string { return (title ?? "").toLowerCase().replace(/[\s™®©:;.,!?'’"“”()\[\]_–—-]/g, "") }         // a name, however it is written
    readonly property string unseen: windows.item?.unseen ?? ""
    readonly property bool two: !!running && unseen !== ""
    onUnseenChanged: Qt.callLater(claim)
    onRunningChanged: Qt.callLater(claim)
    function claim(): void { const w = running || over || page === "starting" || !home.ready ? null : windows.item?.of(w => w.win === unseen)[0]; if (w) { adopt(w) } }
    property var dropped: null           // the game that was given up before it had a window: {id, house, at}
    function drop(): void {              // Steam's windows say which game they are, so there nothing can be mixed up
        dropped = !running || running.tool || /^steam:/.test(running.id) ? null : { id: running.id, house: running.id.split(":")[0], at: Date.now() };
        running = null;
        windows.item?.giveUp();
    }

    // The launcher starts the game, through the person's own systemd (tgos.console.facts), as in the start menu: the game is never our child (INV-22).
    function play(entry): void {
        if (windows.item?.closing && !windows.item.lives) { running = null }            // it has just closed
        if (running?.id === entry.id) { front(); if (entry.tool && there) { host.ask("launch", { id: entry.id }, answer => { }) } return }        // a store shows the window that is made for a couch
        if (running && !running.tool) { wanted = entry; over = "change"; return }
        const list = windows.item;
        store = wanted = running = null;
        over = "";
        visiting = false;
        starting.begin(entry);
        const house = entry.id.split(":")[0], kin = [house, dropped?.house], open = !!list?.follow(entry, !!dropped && !entry.tool && house !== "steam" && (kin[0] === kin[1] || kin.includes("epic")) && dropped.id !== entry.id && Date.now() - dropped.at < 180000);
        if (list?.there) { running = entry; since = 0 }
        page = "starting";
        if (open) { starting.opened = true; ahead.restart(); if (!entry.tool) { return } }
        host.ask(entry.tool ? "launch" : "play", { id: entry.id }, answer => { if (answer.error && starting.game === entry && !starting.opened) { starting.failed = true; running = null } });
    }
    function front(): void {
        const stays = floats && windows.item.its().includes(under);          // it lies under the menu, and is the window in use
        if (floats && !stays) { windows.item.front() }
        yieldTo();
        over = "";
        visiting = false;
        turns = there && page !== "starting";
        if (!turns) { page = "starting" }
        if (!stays) { windows.item?.forward() }
    }
    function quit(): void {
        const next = wanted;
        if (there && !windows.item.lives) {
            if (clear && page === "starting") { page = "home"; const at = home.row.findIndex(g => g.id === running.id); if (at >= 0) { home.index = at } }          // nobody sees it, and it is there as soon as the game is gone
            over = "quit";
            windows.item.quit();
            return;
        }
        drop();                          // nothing of it is open
        wanted = null;
        over = "";
        if (next) { play(next) } else if (page === "starting") { page = "home" }
    }
    function ended(): void {             // the game has closed: the home screen is there, on the game
        if (over !== "quit" && page === "starting") { closed = Date.now() }
        const was = running, next = over === "quit" ? wanted : null, at = home.row.findIndex(g => g.id === was.id), list = windows.item, seen = active ? null : list?.active();
        running = wanted = null;
        if (over === "change" || over === "quit") { over = "" }
        if (!next && store && list?.still(store.id)) {                    // back in the store it was started in
            starting.begin(store);
            running = store;
            store = null;
            list.follow(running);
            starting.opened = true;
            since = Date.now();
            if (page === "starting" && !over && active) { list.forward() }
            return;
        }
        store = null;
        if (visiting) { visiting = false }
        if (page === "starting") { page = "home"; if (at >= 0) { home.index = at } }
        if (!seen || list.nobodys(seen)) { requestActivate(); list?.front() }      // not over a program that somebody is using now
        if (next) { play(next) } else { read() }
    }
    function leave(what: string): void {
        const pc = trial ? null : session.item;
        going = what;
        asked = false;
        leaving.text = what === "off" ? qsTr("Turning off…") : qsTr("Restarting…");
        leaving.about = what === "off" ? qsTr("A program on the desktop is asking something. Your PC turns off once it has an answer.") : qsTr("A program on the desktop is asking something. Your PC restarts once it has an answer.");
        over = pc ? "leaving" : "";
        if (!pc && !trial) { host.say(qsTr("That didn’t work."), "circle-alert") }
        if (pc) { what === "off" ? pc.requestShutdown(pc.skip) : pc.requestReboot(pc.skip) }
    }
    // KWin asks every window to close before the PC turns off, ours too. As long as another program has not closed, ours stays: behind it there is a desktop, on which nothing can be answered with a controller.
    property string going                // off or restart
    property bool asked: false
    property int answered: -1            // the question of KWin's that has its answer
    readonly property var others: windows.item?.others ?? []
    readonly property bool alone: asked && !others.length
    onClosing: close => {
        if (gone) { return }
        if (!shell) { if (over === "leaving" && others.length) { close.accepted = false; asked = true } return }
        close.accepted = false;
        if (asked || going === "desktop") { return }
        if (going) { asked = true; return }
        session.item?.ends(yes => { if (yes) { going = "end"; asked = true } else if (over !== "sure") { host.desktop(null) } });          // Alt+F4, or the end of the session that somebody asked for elsewhere
    }
    onAloneChanged: if (alone) { bye(shell ? 3 : 0) }              // 3: the session ends too, so nobody needs the desktop (tgos.console.shell)
    property bool gone: false            // Qt asks its windows first, also when we end it ourselves
    property var bye: code => { gone = true; if (code) { Qt.exit(code) } else { Qt.quit() } }

    // Console mode takes the place of the desktop, once its own picture is there, and gives it back before it closes (tgos.console.shell)
    property bool shell: false           // no desktop is behind it
    property bool drawn: false
    onFrameSwapped: { empty = next; if (lifts && empty) { up() } if (!drawn) { drawn = true; Qt.callLater(replace) } }
    property bool slow: false            // the desktop takes its time to end: a program that somebody opens meanwhile has the whole screen all the same, and stays in front afterward
    property bool copies: false          // or it can't end yet
    property bool tried: false           // and we ask once more
    function replace(): void { if (!again) { toFront() } lasts.restart(); host.ask("alone", {}, replaced) }
    function toFront(): void { if (!active && !over && !slow && !tried && (again ? again !== "game" || !windows.item?.active() : !running)) { windows.item?.front() } }          // KWin may leave a window that opens by itself behind the one in use
    function replaced(answer: var): void {
        lasts.stop();
        toFront();
        shell = !!answer.alone;
        copies = !!answer.busy;
        slow = slow && !!answer.error;
        if (answer.busy && !later.running) { toast.say(qsTr("Your desktop is still copying files."), "monitor") }
        if ((answer.busy || answer.error) && going !== "desktop") { later.restart() }        // on the way to the desktop the next question would end the one that is just coming
    }
    function fill(): void { if (windows.item) { windows.item.fills = shell || slow || copies; windows.item.look() } }
    onSlowChanged: fill()
    onCopiesChanged: fill()
    Timer { id: lasts; interval: 3000; onTriggered: window.slow = true }
    Timer { id: later; interval: 5000; onTriggered: { window.tried = true; window.replace() } }
    // After a crash the next console mode opens by itself (tgos.console.shell), and what was in front then stays there. So the service knows at any time whether that is a program or one of our pages
    property string again: Qt.application.arguments.find(a => a.startsWith("again="))?.slice(6) ?? ""         // "game" or "home": the last one has closed by itself
    property bool hides: again === "game"        // KWin puts every new window in front, unless it is minimized. So ours opens like that and takes its place behind the game, which never loses the buttons
    Timer { property int times: 0; interval: 100; repeat: true; running: window.hides; onTriggered: { const is = windows.item?.behind() ?? false; if (is || ++times > 30) { window.hides = false; if (!is) { window.hide(); window.showFullScreen() } } } }
    readonly property bool theirs: clear || visiting || !active && !!foremost && windows.item.shows(foremost)
    property bool stood: false
    Timer { interval: 300; running: window.stood !== window.theirs && window.going !== "desktop"; onTriggered: { window.stood = window.theirs; host.ask("stands", { in: window.theirs ? "game" : "home" }, () => { }) } }
    Timer { interval: 400; running: window.again !== "" && window.active && window.stage === 3 && home.ready && window.page === "home" && !window.clear && !window.over; onTriggered: { window.again = ""; toast.say(qsTr("Console mode closed by itself and is back."), "rotate-ccw") } }
    function desk(): void {
        if (going === "desktop") { return }
        const since = Date.now(), done = () => { cools.interval = homeward ? Math.max(1, since + Look.cooled - Date.now()) : 1; cools.start() };       // the ring isn't cut off by a desktop that comes at once
        later.stop();
        lasts.stop();
        if (!shell && !slow) { done(); return }
        going = "desktop";
        leaving.text = qsTr("Opening your desktop…");
        over = "leaving";
        notices.item?.portal(false);
        host.ask("desktop", { steam: windows.item?.still("steam") ?? false }, answer => {
            if (answer.desktop) { done(); return }
            going = "";
            notices.item?.portal(true);
            if (!shell) { tried = true; replace() }
            host.question({ title: qsTr("The desktop didn’t open"), text: qsTr("Try again, or stay here and restart your PC from the menu."), stay: qsTr("Stay here"), go: qsTr("Try again"), icon: "monitor" }, desk);
        });
    }
    readonly property var held: notices.item?.held ?? null
    onHeldChanged: if (held) { hold() } else if (over === "sure" && sure.request.held) { asked = false; over = going = "" }         // somebody has answered it on the desktop. If the PC goes off, it does so without us
    onAskedChanged: windows.item?.fix(asked)
    onShellChanged: fill()
    onOverChanged: { settle(); if (over !== "notice") { reading = null } if (!over && visiting) { Qt.callLater(returns) } if (over === "menu") { toast.leave() } if (held) { Qt.callLater(hold) } else if (!over) { Qt.callLater(claim) } }       // whatever took its place: as long as nobody has answered, the PC goes off all the same
    function hold(): void {
        if (shell && held && !going) { going = "end" }                // somebody has asked for the end of the session elsewhere, and only here can it be answered
        if (!held || held.id === answered || !going || going === "desktop" || over === "sure" && sure.request.held) { return }
        const one = others.length < 2, off = going === "off", end = going === "end", text = one ? qsTr("It may be asking you to save.") : qsTr("%1 and %2 may be asking you to save.").arg(others.slice(0, -1).join(", ")).arg(others.slice(-1)[0]);
        host.question({ held: true, title: one ? qsTr("%1 isn’t closing").arg(others[0] ?? qsTr("A program")) : qsTr("Some programs aren’t closing"), text: text + " " + (end ? qsTr("In 2 minutes it closes anyway.") : off ? qsTr("In 2 minutes your PC turns off anyway.") : qsTr("In 2 minutes your PC restarts anyway.")),
            stay: qsTr("Go back"), go: end ? qsTr("Close anyway") : off ? qsTr("Turn off anyway") : qsTr("Restart anyway"), icon: end ? "x" : off ? "power" : "rotate-ccw" }, () => { over = "leaving"; answered = held?.id ?? -1; notices.item.go(true) }, () => { asked = false; going = ""; answered = held?.id ?? -1; notices.item.go(false); windows.item.show() });
        rise();                          // the program's own question may lie over ours, and it needs a mouse
    }
    function choose(what: string): void {
        const act = {
            close: () => { if (running) { front() } else { over = "" } }, cancel: back,
            home: () => { over = ""; visiting = false; page = "home" }, library: () => { over = ""; visiting = false; page = "library" }, settings: () => { settings.laid = visiting; if (visiting) { beneath = page; page = "settings"; over = "" } else { over = ""; page = "settings" } }, desktop: () => host.desktop(running ? () => over = "menu" : null),
            beside: () => { const next = wanted; running = wanted = null; over = ""; play(next) },
            quit: () => { wanted = null; switcher.resume = false; if (!running) { top.refuse() } else if (there) { over = "change" } else { quit() } }, end: quit, force: () => { change.forced = true; host.ask("stop", { pids: windows.item.pids() }, answer => { }) },
            notes: () => host.choose(qsTr("Notices"), notices.item.kept.map(n => ({ text: n.title || n.from, about: n.title ? n.from : "", icon: "bell", what: () => pick(n) })), "menu"),
            switch: () => { look(); switcher.start(true); over = "switch" },
            power: () => over = "power", sleep: () => { over = ""; if (!trial) { session.item?.suspend() } }, restart: () => leave("restart"), off: () => leave("off") }[what];
        if (act) { act() } else { top.refuse() }
    }

    // What the settings and the way to new games ask of the window
    readonly property alias asks: host
    QtObject {
        id: host
        property var kept: null
        property var wifi: null          // Wifi.qml, while the settings have it
        readonly property bool active: window.ours
        readonly property string controller: pad.item?.kind ?? ""
        readonly property var running: window.running
        readonly property var meter: window.meterItem
        function ask(what: string, value: var, done: var): void { if (service.item) { service.item.ask(what, value, done) } else { done({ error: "no service" }) } }
        function choose(title: string, options: var, up: var): void { choice.request = { title: title, options: options, up: up }; window.over = "choice" }        // `up`: where "Back" leads
        function type(request: var, done: var): void { typing.request = request; typing.done = done; window.over = "typing" }
        function say(words: string, icon: string): void { toast.say(words, icon) }
        // Changes the TV's picture, and asks whether it can be seen, wherever the controller is by then. `done` hears what the TV has: after the change, and again if it went back
        function picture(value: var, done: var): void {
            ask("screen", value, answer => {
                done(answer);
                if (answer.error) { return }
                kept = is => ask(is ? "keep" : "back", {}, () => ask("screen", { name: answer.uuid ?? value.name }, done));
                keep.seconds = 14;
                window.over = "keep";
            });
        }
        // One question before something that can't be taken back from the couch. {title, text, stay, go, icon}
        function question(request: var, done: var, not: var): void { sure.request = request; sure.index = 0; sure.done = done; sure.not = not ?? null; window.over = "sure" }
        function restart(): void {
            question({ title: qsTr("Restart now?"), text: window.running ? window.two ? qsTr("%1 and another game are still running. Save first.").arg(window.running.name) : qsTr("%1 is still running. Save first.").arg(window.running.name) : qsTr("It takes about a minute."), stay: qsTr("Not now"), go: qsTr("Restart"), icon: "rotate-ccw" }, () => window.leave("restart"));
        }
        function desktop(not: var, why: var): void {          // `why`: what can only be done there, {title, text}
            question({ title: why?.title ?? qsTr("Go to the desktop?"), text: why?.text ?? (window.running ? qsTr("%1 stays open. You’ll need a mouse or keyboard.").arg(window.running.name) : qsTr("You’ll need a mouse or keyboard.")), stay: why ? qsTr("Not now") : qsTr("Stay"), go: qsTr("Desktop"), icon: "monitor" },
                () => { window.over = ""; window.visiting = false; window.page = "home"; if (!window.trial) { window.desk() } }, not);
        }
    }
    Timer { id: cools; onTriggered: { aside.interval = Math.max(windows.item?.aside() ? 400 : 1, window.calm || !window.shell ? 1 : 300); goes.start(); aside.start() } }
    Timer { id: aside; onTriggered: window.bye(0) }                        // KWin has put the game out of the way by then
    NumberAnimation { id: goes; property real value: 1; target: goes; property: "value"; to: 0; duration: window.calm || !window.shell ? 1 : 260; easing.type: Easing.OutCubic }        // the desktop is there, and shows through at once
    function kept(is: bool): void { const done = host.kept; host.kept = null; over = ""; if (done) { done(is) } }
    function shop(): void {
        host.ask("launchers", {}, answer => {
            const all = (answer.launchers ?? []).map(l => Object.assign({ tool: true, store: "" }, l));
            if (answer.error) { host.say(qsTr("That didn’t work."), "circle-alert"); return }
            if (!all.length) { host.desktop(null, { title: qsTr("Get Steam first"), text: qsTr("Install it on the desktop, with a mouse or keyboard.") }) }
            else if (all.length === 1) { play(all[0]) }
            else { host.choose(qsTr("Get games"), all.map(l => ({ text: l.name, about: l.about, own: l.icon, what: () => play(l) }))) }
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
        Qt.callLater(claim);
    }
    property int tries: 0                // a launcher that was busy, a drive that comes late: ask again, less and less often
    Timer { interval: 4000 * (1 + window.tries); repeat: true; running: library.unread && window.active && window.tries < 15; onTriggered: { window.tries++; window.read() } }
    onPageChanged: { turns = false; Qt.callLater(claim) }
    readonly property bool shelf: page === "library"
    onShelfChanged: if (shelf) { tries = 0; if (home.ready) { read() } }
    Connections {
        target: windows.item
        function onPlayingChanged(): void {
            if (windows.item.playing) { starting.opened = true; window.running = window.running ?? starting.game; window.since = Date.now() }
            else if (window.running && starting.opened) { window.ended() }
        }
        function onEntered(steam: string, name: string): void {         // in the store that is open, somebody has started a game
            const shop = window.running ?? starting.game;
            starting.begin(home.games.find(g => steam && g.id === "steam:" + steam) ?? { id: "window:" + name, name: name, store: "" });
            window.store = shop;
            window.running = starting.game;
        }
        function onEither(w: var): void { window.adopt(w) }
    }
    Timer { interval: 5000; running: !!window.running && starting.gaveUp && window.page !== "starting" && window.over !== "change"; onTriggered: window.drop() }       // it never opened, and nobody waits for it anymore
    Connections {                        // a new window of the game belongs in front. KWin does that itself when the start carried the press of the button along, and not every launcher hands it on
        target: windows.item
        function onBared(w: var): void { if (!window.ours && !window.lifts) { window.clear = true; window.yieldTo(); windows.item.front(); windows.item.raise([w]) } }        // this window goes right behind it
        function onOpened(): void { if (window.page === "starting" && !window.over) { ahead.restart() } }
    }
    Timer { id: ahead; interval: 500; onTriggered: if (window.active && window.page === "starting" && !window.over) { windows.item.forward() } }
    readonly property var news: notices.item?.waiting[0] ?? null           // a notice waits until nothing else asks for an answer and no game is about to open
    Timer { interval: 400; running: window.ours && !!window.news && !window.over && !window.pressed && window.page !== "starting"; onTriggered: { notice.since = Date.now(); notice.title = window.news.title; notice.text = window.news.text; window.over = "notice" } }
    onNewsChanged: if (over === "notice" && !reading) { over = "" }       // told, or taken back by whoever sent it. The next one opens on its own
    function told(): void { if (Date.now() - notice.since < 600) { notice.refuse() } else { over = ""; notices.item?.told() } }      // a press that was meant for what was there before does not count
    // One that somebody picked in the menu. It lies over a game as the menu does, and "Back" leads to the others
    property var reading: null
    function pick(n: var): void { reading = n; notice.since = 0; notice.title = n.title || n.from; notice.text = n.text; over = "notice" }
    function visit(n: var): void {       // what it is about comes to the front like any other program, with this window between it and a game
        const failed = () => host.say(qsTr("%1 didn’t open.").arg(n.from || n.title), "circle-alert");
        over = "";
        visiting = false;
        host.say(qsTr("Opening %1…").arg(n.from || n.title), "bell");
        windows.item.wait(failed);
        if (!notices.item.open(n)) { windows.item.awaited = null; failed() }
    }
    readonly property alias windowsItem: windows.item
    readonly property alias noticesItem: notices.item
    Loader { id: windows; source: "Windows.qml"; onLoaded: { item.me = window.me; item.ask = host.ask } }
    Loader { id: calm_; source: "Calm.qml" }
    Loader { id: service; source: "Service.qml"; onLoaded: window.read() }
    Connections { target: service.item; function onWanted(): void { window.requestActivate(); windows.item?.front() } }
    Loader { id: sound; source: "Sound.qml" }
    Loader { id: notices; source: "Notices.qml" }
    Binding { target: notices.item; property: "front"; value: window.ours; when: !!notices.item }
    Binding { target: notices.item; property: "alone"; value: window.shell; when: !!notices.item }
    Connections { target: notices.item; function onPassing(title: string): void { toast.say(title, "bell") } }
    // The messages that also count during a game. While it is in front they lie over it (Above.qml), if no desktop is there: that one shows the volume itself
    function tell(words: string, icon: string): void { (ours || !above.item ? toast : above.item).say(words, icon) }
    Loader { id: above; source: "Above.qml"; active: window.shell && window.stage === 3 }          // not "asynchronous": behind a game Qt took its time with that, and the first messages were lost
    Binding { target: above.item; property: "calm"; value: window.calm; when: !!above.item }
    Binding { target: above.item; property: "ours"; value: window.ours; when: !!above.item }
    readonly property alias aboveItem: above.item
    // The performance overlay. With the desktop there it has no place: it belongs to console mode
    readonly property bool plays: { const list = windows.item, w = foremost; return !active && !!w && !list.nobodys(w) && !list.wants(w) && (list.game(w) || !!running && !running.tool && list.its().includes(w)) }
    Loader { id: gauge; source: "Meter.qml"; active: window.shell && window.stage === 3; onLoaded: host.ask("overlay", {}, answer => { if (gauge.item && answer.show) { gauge.item.show = answer.show } }) }
    Binding { target: gauge.item; property: "calm"; value: window.calm; when: !!gauge.item }
    Binding { target: gauge.item; property: "game"; value: window.plays; when: !!gauge.item }
    Binding { target: gauge.item; property: "menu"; value: window.over === "menu" && window.visiting && !!window.running && !window.running.tool && window.there; when: !!gauge.item }
    Binding { target: gauge.item; property: "behind"; value: window.floats && window.over !== "menu"; when: !!gauge.item }
    Binding { target: gauge.item; property: "win"; value: window.plays ? window.foremost?.win ?? null : null; when: !!gauge.item }
    Connections { target: gauge.item; function onChosen(show: string): void { keeps.restart() } }
    Timer { id: keeps; interval: 400; onTriggered: if (gauge.item) { host.ask("overlay", { show: gauge.item.show }, answer => { if (answer.error) { host.say(qsTr("That didn’t work."), "circle-alert") } }) } }       // once for several presses in a row
    readonly property alias meterItem: gauge.item
    Connections { target: sound.item; function onTurned(): void { if (window.ours ? window.over !== "menu" && window.page !== "settings" : above.item) { window.tell(sound.item.muted ? qsTr("Sound off") : Math.round(sound.item.level * 100) + "%", sound.item.muted ? "volume-x" : "volume-2") } } }
    Loader { id: pad; source: "Pad.qml" }
    Binding { target: pad.item; property: "how"; value: window.floats ? "hold" : window.active ? "all" : "center"; when: !!pad.item }
    Connections {
        target: pad.item
        function onCame(is: bool): void { window.tell(is ? qsTr("Your controller is connected.") : qsTr("Your controller is disconnected."), "gamepad-2") }
        function onGo(x: int, y: int): void { if (window.ours) { window.rest(); window.go(x, y) } }
        function onPress(down: bool): void { if (window.ours) { window.rest(); window.press(down) } }
        function onKey(what: string): void {
            window.rest();
            const early = window.early();
            if (what === "center") { window.center() }
            else if (what === "switch") { window.tasks() }
            else if (early) { return }
            else if (window.ours) {
                const act = { back: window.back, more: window.more, start: window.begin, drop: () => window.release(false), x: window.cross }[what];       // "{...}[what]?.()" crashes Qt 6.12.1's compiler
                if (act) { act() }
            }
        }
    }
    function rest(): void { pointer.hide(); lid.item?.hide() }
    onOursChanged: { settle(); if (!ours) { release(false); if (over === "quit") { stuck.restart() } } else if (home.ready) { read() } }
    Timer { id: stuck; interval: 300; onTriggered: if (window.over === "quit" && windows.item?.active()?.name === "org.kde.kwin.killer") { windows.item.front() } }       // KWin's own question about a program that hangs needs a mouse, and ours is here
    Binding { target: Look; property: "scale"; value: sheet.scale }
    Binding { target: Look; property: "dense"; value: sheet.scale * (window.devicePixelRatio || Screen.devicePixelRatio) }           // the screen itself only knows the next whole number: 2 for 175 %
    Timer { interval: 3000; running: true; onTriggered: console.info(`draws ${Math.round(window.width * Look.dense / Look.scale)} by ${Math.round(window.height * Look.dense / Look.scale)} dots, at a scale of ${Look.dense / Look.scale}`) }        // for the journal
    Binding { target: Look; property: "pad"; value: pad.item?.kind || "xbox" }
    readonly property bool weak: (pad.item?.charge ?? -1) >= 0 && pad.item.charge <= 15
    onWeakChanged: if (weak) { tell(qsTr("Your controller’s battery is low."), "battery-low") }
    Loader { id: session; source: "Session.qml" }

    Rectangle {
        id: ground
        anchors.fill: parent
        color: "#07090d"
        opacity: window.stage ? floor.value * goes.value : 0
        visible: opacity > 0
        Spring { id: floor; target: window.glass ? 0 : 1; calm: window.still; Component.onCompleted: jump() }
    }
    Item {
        id: sheet
        width: 1920
        height: 1080
        anchors.centerIn: parent
        scale: Math.min(window.width / 1920, window.height / 1080)
        opacity: window.stage ? goes.value : 0.004

        Item {
            id: pages
            anchors.fill: parent
            enabled: window.stage > 1 && !window.over && !window.going       // for the mouse: what lies over them has it alone
            opacity: veil.value * (1 - switcher.shown)
            visible: opacity > 0
            // only the picture comes nearer. Words that are stretched look ragged as long as it lasts, so what has any moves without changing its size
            readonly property real near: homeward_.value + (window.stage < 3 ? 1 - window.settles : 0)
            transform: Translate { y: 40 * pages.near }
            Spring { id: homeward_; target: window.homeward ? 1 : 0; response: 0.0012 * Look.closed; calm: window.still }
            Spring { id: veil; target: window.clear ? 0 : 1; calm: window.still; Component.onCompleted: jump() }
            Scene {                      // the picture and the name of a game, for the three pages that are about one
                id: scene
                readonly property var about: ({ library: library.game, game: game.game, starting: starting.game })[place] ?? home.here
                readonly property var whose: about === home.here ? home.pictured : about
                anchors.fill: parent
                calm: window.calm
                place: window.page
                zoom: 1 + 0.12 * pages.near
                game: about
                image: whose ? whose.hero || whose.wide || "" : ""
            }
            Home {
                id: home
                anchors.fill: parent
                told: scene.shown
                telling: scene.said
                behind: scene.picture
                calm: window.calm
                clock: now.text
                running: window.running?.id ?? ""
                there: window.there
                battery: pad.item?.charge >= 0 ? pad.item.charge + "%" : ""
                apps: [{ name: qsTr("Library"), about: qsTr("Every game you’ve installed"), image: Qt.resolvedUrl("library.svg").toString(), page: "library" },
                    { name: qsTr("Get games"), about: qsTr("Open a store"), image: Qt.resolvedUrl("store.svg").toString(), page: "store" },
                    { name: qsTr("Settings"), about: qsTr("Wi-Fi, controllers, sound and your TV"), image: Qt.resolvedUrl("settings.svg").toString(), page: "settings" }]
                onChosen: entry => { if (entry.page === "store") { window.shop() } else if (entry.page) { window.page = entry.page } else { window.play(entry) } }
                visible: opacity > 0
                enabled: window.page === "home"
                opacity: 1 - gone_.value
                away: gone_.value
                Spring { id: gone_; target: window.page === "home" ? 0 : 1; calm: window.calm }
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
                enabled: window.page === "library"
                opacity: Math.max(open.value, warm.running ? 0.004 : 0)
                transform: Translate { y: 30 * (1 - open.value) }
                Timer { interval: 900; running: home.ready && home.games.length > 0; onTriggered: if (window.page === "home") { warm.start() } }
                Timer { id: warm; interval: 250 }            // drawn once where nobody sees it, while nothing moves, so that opening it for the first time doesn't have to make forty covers at once
                Spring { id: open; target: window.page === "library" ? 1 : 0; calm: window.calm }
            }
            GamePage {
                id: game
                anchors.fill: parent
                calm: window.calm
                clock: now.text
                running: !!game.game && window.running?.id === game.game.id
                there: window.there
                onChosen: entry => window.play(entry)
                visible: opacity > 0
                enabled: window.page === "game"
                opacity: shown
                shown: seen.value
                Spring { id: seen; target: window.page === "game" ? 1 : 0; calm: window.calm }
            }
            Starting {
                id: starting
                anchors.fill: parent
                calm: window.calm
                closing: windows.item?.closing ?? false
                launcher: windows.item?.launcher ?? false
                onAsked: windows.item.showLauncher()
                onResumed: window.front()
                onRetried: { const entry = starting.game; window.drop(); window.play(entry) }
                visible: opacity > 0
                opacity: shown
                shown: begun.value
                Spring { id: begun; target: window.page === "starting" ? 1 : 0; calm: window.calm }
            }
        }
        // always in this window: Qt doesn't draw such a ring anymore once it has moved into another one
        Loader {
            id: ring
            anchors.centerIn: parent
            width: window.width / sheet.scale; height: window.height / sheet.scale
            active: window.stage < 3 || window.homeward
            sourceComponent: Dial { sheet: Look.scale; back: window.homeward; began: back ? 0 : Look.began; word: back ? qsTr("Desktop") : qsTr("Console mode"); opens: window.stage === 2 }
        }
    }
    Loader { id: lid; source: "Over.qml"; onLoaded: item.open = Qt.binding(() => window.floats || window.fades) }
    Connections { target: lid.item; function onTaken(): void { window.floats = window.fades = false } function onBack(): void { window.undo() } function onRolled(by: int): void { window.roll(by) } }         // the controller is the game's again, and the center button opens the menu anew
    Item {
        id: cover                        // what may lie over a game. It is in this window, on top of the pages, or in the one of Over.qml
        parent: lid.item?.open ? lid.item.place : window.contentItem
        z: 1
        width: 1920
        height: 1080
        anchors.centerIn: parent
        scale: sheet.scale
        opacity: sheet.opacity
        Settings {
            id: settings
            anchors.fill: parent
            calm: window.still
            clock: now.text
            host: host
            open: window.page === "settings"
            enabled: open && !window.over
            visible: opacity > 0
            opacity: into.value * (1 - switcher.shown)
            transform: Translate { y: settings.laid ? 0 : 30 * (1 - into.value) }
            shown: into.value
            onBeside: window.center()
            Spring { id: into; target: settings.open && (!window.clear || window.laid) ? 1 : 0; response: settings.laid ? Look.slow : Look.quick; calm: window.still; Component.onCompleted: jump() }
        }
        Menu {
            id: menu
            anchors.fill: parent
            calm: window.still
            open: window.face === "menu"
            clock: now.text
            battery: pad.item?.charge >= 0 ? pad.item.charge + "%" : ""
            game: window.running
            icon: { const list = windows.item; return !window.running?.tool ? null : (list?.shown.length ? list.its()[0]?.model.decoration : null) ?? window.running.icon ?? null }
            there: window.there
            minutes: !window.since ? -1 : window.running ? (now.time - window.since) / 60000 : 0
            sound: sound.item
            meter: gauge.item
            notes: notices.item?.kept.length ?? 0
            others: windows.item?.there ? windows.item.shown.length : -1
            onChosen: what => window.choose(what)
        }
        Switcher {
            id: switcher
            anchors.fill: parent
            calm: window.still
            open: window.face === "switch"
            clock: now.text
            glass: window.airy
            came: window.visiting && cards[0]?.key === window.last
            cards: open ? (windows.item?.shown ?? []).map(w => window.card(w)).concat(window.tray) : []
            onChosen: key => window.goTo(key)
            onShut: key => window.shut(key)
        }
        Question {
            id: power
            anchors.fill: parent
            calm: window.still
            open: window.face === "power"
            title: window.running ? window.two ? qsTr("%1 and another game are still running").arg(window.running.name) : qsTr("%1 is still running").arg(window.running.name) : qsTr("Power")
            text: (window.running ? (window.two ? qsTr("Turning off or restarting quits them. Save first.") : qsTr("Turning off or restarting quits it. Save first.")) + " " : "") + (locks ? qsTr("After sleep, you’ll need a keyboard to unlock your PC.") : "")
            property bool locks: true
            onOpenChanged: if (open) { host.ask("password", {}, answer => locks = answer.on ?? true) }
            answers: [{ text: qsTr("Cancel"), icon: "x", what: "cancel" }, { text: qsTr("Sleep"), icon: "moon", what: "sleep" }, { text: qsTr("Restart"), icon: "rotate-ccw", what: "restart" }, { text: qsTr("Turn off"), icon: "power", what: "off" }]
            onChosen: what => window.choose(what)
        }
        Question {
            id: change
            readonly property bool closing: window.over === "quit"
            readonly property bool early: !window.there && !closing             // it has not opened yet
            property bool hangs: false
            property bool forced: false
            readonly property string name: window.running?.name ?? ""
            readonly property bool tool: window.running?.tool ?? false          // a store or another program, no game
            anchors.fill: parent
            calm: window.still
            open: window.face === "change" || window.face === "quit"
            title: closing ? qsTr("Quitting %1…").arg(name) : early ? qsTr("%1 is still starting").arg(name) : window.wanted ? qsTr("%1 is still running").arg(name) : qsTr("Quit %1?").arg(name)
            text: hangs ? qsTr("It isn’t closing. Maybe it asks something. If you force it to quit, you lose what you didn’t save.") : closing ? qsTr("If it asks something, go back and answer.")
                : early ? qsTr("Start %1 instead?").arg(window.wanted?.name ?? "") : window.wanted ? qsTr("Quit it to start %1? Save first.").arg(window.wanted.name) : qsTr("Save first.")
            answers: [{ text: closing || tool ? qsTr("Go back") : early ? qsTr("Keep waiting") : qsTr("Keep playing"), icon: "play", what: "close" }].concat(hangs ? [{ text: qsTr("Force quit"), icon: "x", what: "force" }] : closing ? []
                : [{ text: early ? qsTr("Start it") : tool ? qsTr("Quit") : qsTr("Quit game"), icon: early ? "arrow-right" : "x", what: "end" }], window.wanted && !early && !closing && !window.since ? [{ text: qsTr("Start anyway"), icon: "arrow-right", what: "beside" }] : [])        // it was open before anybody pressed Play here: perhaps it's no game at all, but a recorder from Steam
            onChosen: what => window.choose(what)
            onClosingChanged: hangs = forced = false
            Timer { interval: 10000; running: change.closing && !change.hangs && !change.forced; onTriggered: change.hangs = true }
        }
        Question {
            id: sure
            property var request: ({ title: "", text: "", stay: "", go: "", icon: "" })
            property var done: null
            property var not: null
            anchors.fill: parent
            calm: window.still
            open: window.face === "sure"
            title: request.title
            text: request.text
            answers: [{ text: request.stay, icon: "arrow-left", what: "stay" }, { text: request.go, icon: request.icon, what: "go" }]
            onChosen: what => { window.over = ""; if (what === "go") { done() } else if (not) { not() } }
        }
        Choice { id: choice; anchors.fill: parent; calm: window.still; open: window.face === "choice"; onChosen: what => { window.over = ""; what() } }
        Typing { id: typing; property var done: null; anchors.fill: parent; calm: window.still; open: window.face === "typing"; onChosen: text => { window.over = ""; done(text) } }
        Question {                       // nobody has to answer: the old picture comes back by itself
            id: keep
            property int seconds: 0
            anchors.fill: parent
            calm: window.still
            open: window.face === "keep"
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
            calm: window.still
            open: window.face === "notice"
            alone: answers.length < 2
            answers: window.reading?.way ? [{ text: qsTr("Open"), icon: "arrow-right", what: "open" }, { text: qsTr("Clear"), icon: "x", what: "clear" }] : [{ text: qsTr("OK"), icon: "check", what: "ok" }]
            onChosen: what => { const it = window.reading; if (!it) { window.told() } else if (what === "open") { window.visit(it) } else { notices.item.clear(it.id); if (notices.item.kept.length > 1) { notices.item.kept = notices.item.kept.filter(n => n.id !== it.id); window.choose("notes") } else { window.over = "menu" } } }
        }
        Leaving { id: leaving; anchors.fill: parent; calm: window.still; open: window.face === "leaving"; hides: window.going !== "desktop"; ring: window.homeward }
        Hints {                          // of the page or of what lies over it. None while the ring is there, and none when another program has the screen
            anchors { left: parent.left; right: parent.right; rightMargin: 96; bottom: parent.bottom; bottomMargin: 60 }
            calm: window.still
            grounded: window.airy && window.over !== "switch"
            list: window.stage < 3 || window.behind || window.clear && !window.over && !window.laid ? [] : window.top.hints
        }
        Toast { id: toast; calm: window.calm }
    }
    Item {
        id: keys
        focus: true
        Keys.onPressed: event => event.accepted = typed(event.key, event.text, event.isAutoRepeat)
        function typed(key: int, text: string, again: bool): bool {
            pointer.hide();
            if (window.over === "typing" && ![Qt.Key_Left, Qt.Key_Right, Qt.Key_Up, Qt.Key_Down, Qt.Key_Escape, Qt.Key_Home].includes(key)) {      // a real keyboard
                if (key === Qt.Key_Backspace || key === Qt.Key_Delete) { typing.drop() } else if (key === Qt.Key_Return || key === Qt.Key_Enter) { if (!again) { typing.finish() } } else if (text >= " ") { typing.add(text) }
                return true;
            }
            const way = { [Qt.Key_Left]: [-1, 0], [Qt.Key_Right]: [1, 0], [Qt.Key_Up]: [0, -1], [Qt.Key_Down]: [0, 1] }[key];
            const act = { [Qt.Key_Escape]: window.back, [Qt.Key_Backspace]: window.back, [Qt.Key_Y]: window.more, [Qt.Key_X]: window.cross, [Qt.Key_Home]: window.center, [Qt.Key_M]: window.center, [Qt.Key_Tab]: window.tasks }[key];
            if (way) { window.go(...way) }
            else if (again || window.early() && ![Qt.Key_Home, Qt.Key_M, Qt.Key_Tab].includes(key)) { }
            else if (key === Qt.Key_Return || key === Qt.Key_Enter || key === Qt.Key_Space) { window.press(true) }
            else if (act) { act() }
            else { return false }
            return true;
        }
        Keys.onReleased: event => { if ([Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space].includes(event.key) && !event.isAutoRepeat) { window.press(false) } }
    }
    Rectangle {                          // somebody else's question is in front: what lies behind it can't be pressed, and looks like it
        id: dim
        anchors.fill: parent
        z: 1
        color: "#b804060a"
        opacity: dims.value
        visible: opacity > 0
        Spring { id: dims; target: window.asking && !window.glass ? 1 : 0; calm: window.calm }
        Rectangle {
            anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom; bottomMargin: 64 * sheet.scale }
            width: needs.width + 88 * sheet.scale; height: 92 * sheet.scale; radius: height / 2
            color: Look.panel
            border { width: 2 * sheet.scale; color: Look.edge }
            Words { id: needs; anchors.centerIn: parent; text: qsTr("This window needs a mouse or keyboard."); color: Look.text; sheet: 1; size: Look.plain * Look.scale }
        }
    }
    Pointer { id: pointer; anchors.fill: parent; z: 2; onBack: window.undo(); onRolled: by => window.roll(by) }
    Timer { id: now; property real time: Date.now(); readonly property string text: new Date(time).toLocaleTimeString(Qt.locale("en_US"), "h:mm AP"); interval: 1000; repeat: true; running: window.ours; triggeredOnStart: true; onTriggered: time = Date.now() }

    Component.onCompleted: {             // "list=file:…" on the command line: a list for the tests instead of this PC's
        if (!listFile) { if (!service.item) { take({}) } return }
        const ask = new XMLHttpRequest();
        ask.onreadystatechange = () => { if (ask.readyState === XMLHttpRequest.DONE) { let list = {}; try { list = JSON.parse(ask.responseText) } catch (e) { } window.take(list) } };
        ask.open("GET", listFile);
        ask.send();
    }
}
