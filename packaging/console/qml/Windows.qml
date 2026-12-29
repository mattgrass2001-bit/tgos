// Which windows are open, from the list KDE has for task bars. That is how the console knows that a game has opened and closed: no game is looked into.
//
// Whose window is it? Steam's games carry their number: in the name of the window (steam_app_400), or in the unit of systemd that Steam starts them in. A game of another launcher runs in
// that launcher's unit, next to the launcher's own windows, whose names are known. A browser, a voice chat or a password window that opens meanwhile is in neither, and is left alone.
import QtQuick
import org.kde.plasma.workspace.dbus as DBus
import org.kde.taskmanager

Item {
    id: windows
    property string me                   // the console's own name among them
    property var ask: null               // the way to the service, which says to which unit a program belongs
    property var start: null             // what was started: {house, steam: the number of Steam's game, names: of its windows, tool: a store and no game, all: its old windows count too, doubt: another game of this launcher may still open, win, pid, unit: of the window of a program that was open already}
    property var before: []              // the windows that were there before the start
    property bool late: false            // nothing new has opened for a while: perhaps the game was open already
    property bool playing: false         // a window of what was started is open
    property bool closing: false         // its last window has closed. A game's first one often closes before its next one opens
    property bool lives: false           // and the service says that it still runs
    readonly property bool there: { all.count; return of(w => w.name === mine).length > 0 }
    property var others: []              // what else KWin asks to close before the PC goes off, by the names that a person knows. It doesn't ask X11 windows, and they hold nothing up
    property var shown: []               // the windows that somebody can go to, the one that was used last first
    property var foremost: null          // the window in front, when it isn't ours
    property int turn: 0                 // counts up each time another window comes to the front
    property string unseen: ""           // the window of a game that is open and that nobody follows
    function look(): void {
        const names = of(w => holds(w) && (!asked || asked.includes(w.win))).map(called), now = names.filter((n, i) => names.indexOf(n) === i);
        if (now.join("\n") !== others.join("\n")) { others = now }
        const first = active();
        foremost = first && first.name !== mine ? first : null;
        if (fills && foremost) { fit(foremost); if (bare(foremost)) { soon.start() } }
        shown = of(w => shows(w) || wants(w)).sort((a, b) => b.used - a.used || b.index - a.index);
        if (awaited) { const w = shown.find(w => !awaited.old.includes(w.win)); if (w) { awaited = null; Qt.callLater(back, w.win) } }
        unseen = of(w => !nobodys(w) && game(w) && !belongs(w)).slice(-1)[0]?.win ?? "";
    }
    // Without the desktop everything that is open has the whole screen: KWin's own full screen, as if somebody had chosen it in the menu of the window. It gets its size back on the way to the desktop.
    // Not a window that has one size only, such as a question or the picture while a launcher starts, and not Steam, whose own interface for the couch fills the screen by itself: a Steam that KWin
    // has made full would go on drawing behind a game (org.tgos.steamrests). Each window is asked once, so somebody can still make it smaller. One that had the whole screen, and left it while something else was in front, as many a game does, is asked
    // again each time it is back.
    property bool fills: false
    property var grown: []               // the windows that were made full
    function small_(w: var): bool { return shows(w) && w.unit !== null && !houses.steam.names.includes(w.name) && !w.full && !grown.includes(w.win) && !!w.model.IsFullScreenable && (w.once || !!w.model.IsMaximizable) }
    function fit(w: var): void { if (!small_(w)) { return } if (game(w)) { if (settles.of !== w.win) { settles.of = w.win; settles.interval = w.once ? 1000 : 2500; settles.restart() } } else { grow(w) } }
    function grow(w: var): void { grown.push(w.win); all.requestToggleFullScreen(all.makeModelIndex(w.index)) }
    // It may leave it at once again, each time. After five times in a row it stays as it wants to be
    property var returns: ({})
    function again(win: string): void { returns[win] = (returns[win] ?? 0) + 1; if (returns[win] <= 5) { grown = grown.filter(w => w !== win); quiet.restart() } }
    Timer { id: quiet; interval: 10000; onTriggered: windows.returns = {} }
    Timer { id: settles; property string of; interval: 2500; onTriggered: { const w = windows.active(); if (windows.fills && w?.win === of && windows.small_(w)) { windows.grow(w) } of = "" } }        // many a game opens in a window and fills the screen by itself a moment later
    // Whether another program shows behind a game, because the game has left the full screen. There plain ground belongs, and that is our own window right behind it
    function bare(w: var): bool {
        if (w.whole || !w.once && !game(w) || !shows(w)) { return false }
        const from = Math.max(-1, ...of(o => !o.low && o.at < w.at && (o.name === mine || o.whole && o.pid === w.pid)).map(o => o.at));
        return of(o => o.at > from && o.at < w.at && o.pid !== w.pid && !o.low && shows(o)).length > 0;
    }
    signal bared(var w)
    property var tries: ({})             // how often that was asked for, by window: KWin may not do it
    Timer { id: soon; interval: 300; onTriggered: { const w = windows.active(); if (windows.fills && w && windows.bare(w) && (windows.tries[w.win] ?? 0) < 5) { windows.tries[w.win] = (windows.tries[w.win] ?? 0) + 1; windows.bared(w) } } }
    // Somebody has asked a program without a window to show one: the next that opens comes to the front
    property var awaited: null
    function wait(over: var): void { awaited = { old: of(shows).map(w => w.win), over: over }; patient.restart() }
    Timer { id: patient; interval: 10000; onTriggered: { const w = windows.awaited; windows.awaited = null; w?.over() } }
    property var asked: null             // the windows that KWin has asked to close. It asks nothing of one that opens after that, and doesn't wait for it
    function shows(w: var): bool { return w.name !== mine && !system.includes(w.name) && !small.includes(w.name) }         // never one that asks for a password
    // One that wants an answer, and that KDE or a launcher has opened: a password, a file. Nobody may lose it behind our screens
    function wants(w: var): bool { return small.includes(w.name) || prompts.includes(w.name) }
    function holds(w: var): bool { return w.name !== mine && !w.x11 }
    function fix(on: bool): void { asked = on ? of(holds).map(w => w.win) : null; look() }
    readonly property string mine: me.toLowerCase()
    readonly property var houses: ({
        steam: { names: ["steam", "steamwebhelper"], unit: /steam/i }, heroic: { names: ["heroic", "com.heroicgameslauncher.hgl"], unit: /heroic/i },
        lutris: { names: ["lutris", "net.lutris.lutris"], unit: /lutris/i }, epic: { names: ["com.epicgames.launcher", "epicgameslauncher", "epicgameslauncher.exe"], unit: /epicgames|lutris|heroic/i } })
    readonly property var launchers: [].concat(...Object.values(houses).map(h => h.names), small)
    readonly property var small: ["zenity", "org.gnome.zenity", "yad", "kdialog", "org.kde.kdialog"]        // the questions that scripts of the launchers ask
    readonly property var prompts: ["polkit-kde-authentication-agent-1", "org.kde.polkit-kde-authentication-agent-1", "kwalletd6", "org.kde.kwalletd6", "ksecretd", "org.kde.ksecretd", "xdg-desktop-portal-kde",
        "org.freedesktop.impl.portal.desktop.kde", "ksshaskpass", "org.kde.ksshaskpass", "pinentry", "pinentry-qt", "org.gnupg.pinentry-qt", "gcr-prompter", "org.gnome.keyring.systemprompter"]
    readonly property var system: prompts.concat(["plasmashell", "org.kde.plasmashell", "krunner", "org.kde.krunner", "kded6", "org.kde.kded6", "ksmserver-logout-greeter", "org.kde.kwin.killer", "kwin_killer_helper"])
    signal opened()                      // one more window of what was started
    signal entered(string steam, string name)      // a game was started in the store that is open: Steam's number of it, and what its program is called
    signal either(var w)                 // a window has opened that belongs to this game or to the one that was given up before

    function of(test: var): var { const found = []; for (let i = 0; i < list.count; i++) { const w = list.itemAt(i); if (w?.model.IsWindow && test(w)) { found.push(w) } } return found }
    function number(w: var): string { return /^steam_app_([1-9]\d*)$/.exec(w.name)?.[1] ?? /^app-steam-app(\d+)-/.exec(w.unit ?? "")?.[1] ?? "" }
    function called(w: var): string { const m = w.model; return (/^applications:/.test(m.LauncherUrlWithoutIcon) ? m.AppName : m.display) || m.AppName || m.AppId }       // what the start menu calls it, or else the title of its window
    function game(w: var): bool { return number(w) !== "" || Object.values(houses).some(h => h.unit.test(w.unit ?? "")) }
    function silent(w: var): bool { return game(w) || !w.unit || w.fills || /^steam_|\.exe$/.test(w.name) }           // a game, or it could be one, as whatever Proton starts for another launcher: that closes without asking about what isn't saved
    function old(w: var): bool { return before.includes(w.win) }
    function nobodys(w: var): bool { return w.name === mine || system.includes(w.name) || launchers.includes(w.name) }
    function belongs(w: var): bool {
        const s = start;
        if (!s) { return false }
        if (s.tool) { return s.names.includes(w.name) }
        if (s.win && w.win === s.win) { return true }
        if (nobodys(w)) { return false }
        if (s.steam && number(w)) { return number(w) === s.steam }
        if (s.win) { return s.names.includes(w.name) && (w.pid === s.pid || !s.house && !!s.unit && w.unit === s.unit) }      // it was open already: nothing else is its own, least of all a game behind it. All games of a launcher share its unit, and some the name of their window too
        if (s.names.includes(w.name)) { return s.all || !old(w) }
        if (old(w)) { return late && !!w.unit && houses[s.house].unit.test(w.unit) }
        if (w.unit === null) { return false }                    // the answer is on its way
        return houses[s.house].unit.test(w.unit) || !s.names.length && (w.unit === "" || w.fills && !/^app-/.test(w.unit))      // nobody can say whose it is: the first one that opens, or that fills the screen
    }
    function its(): var { const found = of(belongs), fresh = found.filter(w => !old(w) || start.all || start.tool || number(w)); return fresh.length ? fresh : found }

    // Something is about to open: an entry of the library, or a store. True: it is open already
    function follow(entry: var, doubt: bool): bool {
        const [house, id] = entry.id.split(":");
        before = of(w => true).map(w => w.win);
        begin({ house: house, steam: house === "steam" && !entry.tool ? id : "", names: entry.tool ? houses[house].names : [], tool: !!entry.tool, all: false, doubt: doubt });
        return playing;
    }
    // What is open already, although nobody started it here
    function adopt(w: var): void {
        const house = Object.keys(houses).find(h => houses[h].names.includes(w.name));
        before = of(w => nobodys(w) || !number(w) && !(house && houses[house].unit.test(w.unit ?? ""))).map(w => w.win);        // from a store, the games that are open already count
        begin({ house: house ?? Object.keys(houses).find(h => houses[h].unit.test(w.unit ?? "")) ?? "", steam: number(w), names: house ? houses[house].names : number(w) ? [] : [w.name], tool: !!house, all: true, win: w.win, pid: w.pid, unit: w.unit });
    }
    function begin(what: var): void { gone.stop(); start = what; playing = closing = late = ending = lives = false; counted = 0; patience.restart(); count(); look() }
    function giveUp(): void { gone.stop(); playing = closing = lives = false; counted = 0 }         // nobody waits any longer for its next window

    property int counted: 0
    function count(): void {
        if (!start) { return }
        const found = its(), n = found.length;
        if (n && start.doubt) { const w = found[0]; start = null; either(w); return }
        if (n) {
            gone.stop();
            closing = lives = false;
            if (found.every(old)) { start.all = true }           // it was open already
            if (!start.tool && !start.steam) { for (const w of found) { if (!start.names.includes(w.name)) { start.names.push(w.name) } } }
            const more = n > counted;
            unit = found[n - 1].unit ?? "";
            counted = n;
            playing = true;
            if (more) { opened() }
        } else {
            counted = 0;
            if (playing && !closing) { closing = true; since = Date.now(); gone.interval = ending ? 1500 : start.tool ? 4000 : start.house === "epic" && since - first < 60000 ? 30000 : 6000; gone.start() }
        }
        if (start.tool) {
            const game = of(w => !old(w) && w.unit !== null && !nobodys(w) && (number(w) !== "" || w.unit === "" || houses[start.house].unit.test(w.unit)))[0];
            if (game) {
                const n = number(game);
                gone.stop();
                start = { house: start.house, steam: n, names: [game.name], tool: false, all: false };
                counted = 0;
                entered(n, called(game));
                playing = closing = false;
                Qt.callLater(count);
            }
        }
    }
    function still(house: string): bool { return of(w => houses[house]?.names.includes(w.name)).length > 0 }      // this store's window is open

    function raise(found: var): bool { for (const w of found) { all.requestActivate(all.makeModelIndex(w.index)) } return found.length > 0 }
    function shut(win: string): bool { const w = of(w => w.win === win)[0]; if (w) { all.requestClose(all.makeModelIndex(w.index)) } return !!w }
    function show(): void { raise(of(holds).slice(-1)) }           // what holds the PC up
    function front(): void { raise(of(w => w.name === mine)) }
    function behind(): bool {            // ours is minimized, and comes back behind the program in front. KWin makes it full: when Qt does, it asks to be in front too. False: KDE's list doesn't have it yet
        const own = of(w => w.name === mine)[0], seen = active();
        if (!own) { return false }
        if (!seen) { front(); return true }
        const at = all.makeModelIndex(own.index);
        if (!own.full) { all.requestToggleFullScreen(at) }
        if (own.low) { all.requestToggleMinimized(at) }
        raise([seen]);
        return true;
    }
    function forward(): bool { return raise(its()) || raise(asking()) }        // the game, or the launcher's question that holds it up
    function asking(): var { return !start ? [] : of(w => !old(w) && (small.includes(w.name) || !start.tool && houses[start.house]?.names.includes(w.name))).slice(-1) }
    readonly property bool launcher: { all.count; return !!start && !start.tool && (still(start.house) || asking().length > 0) }
    function showLauncher(): bool { const w = asking(); return raise(w.length ? w : of(w => houses[start?.house]?.names.includes(w.name)).slice(-1)) }
    function active(): var { return of(w => w.model.IsActive)[0] ?? null }
    function back(win: string): bool { return raise(of(w => w.win === win)) }
    property bool ending: false          // somebody has asked it to quit
    function quit(): void { ending = true; for (const w of its()) { all.requestClose(all.makeModelIndex(w.index)) } }
    function aside(): bool {             // what fills the screen, so that the desktop can be seen
        const found = of(w => w.fills && w.name !== mine && !w.model.IsMinimized), large = of(w => w.full && !w.fills);
        for (const w of found) { all.requestToggleMinimized(all.makeModelIndex(w.index)) }
        fills = false;
        for (const w of large) { all.requestToggleFullScreen(all.makeModelIndex(w.index)) }
        grown = [];
        return found.length + large.length > 0;
    }
    function pids(): var { return its().map(w => w.pid).filter(p => p > 1) }

    onPlayingChanged: if (playing) { first = Date.now() }
    property real first: 0               // when its first window opened
    property real since: 0               // when its last one closed
    property string unit                 // and what that one belonged to
    // A game's own launcher may be gone long before the game opens. So in the first minutes the service looks whether anything of the game still runs
    function check(): void {
        const it = start, over = () => { playing = closing = lives = false };
        if (!it || it.tool || it.house === "epic" || !unit || unseen || ending || !ask || since - first > 300000 || Date.now() - since > 60000) { over(); return }       // Epic's own launcher is a Windows program
        ask("alive", { unit: unit }, answer => { if (start !== it || !closing) { return } if (answer.alive && !ending) { lives = true; gone.interval = 3000; gone.restart() } else { over() } });
    }
    Timer { id: gone; interval: 6000; onTriggered: windows.check() }
    Timer { id: patience; interval: 20000; onTriggered: { windows.late = true; windows.count() } }
    TasksModel { id: all; groupMode: TasksModel.GroupDisabled; sortMode: TasksModel.SortDisabled; filterByScreen: false; filterByVirtualDesktop: false; filterByActivity: false }
    Repeater {
        id: list
        model: all
        Item {
            id: one
            required property var model
            required property int index
            readonly property string win: String(model.WinIdList)
            readonly property string name: (model.AppId ?? "").toLowerCase()
            readonly property int pid: model.AppPid ?? 0
            readonly property bool full: !!model.IsFullScreen
            readonly property bool fills: full && !windows.grown.includes(win)          // by its own will
            readonly property bool whole: full || !!model.IsMaximized
            readonly property bool low: !!model.IsMinimized
            readonly property int at: model.StackingOrder ?? 0       // how far in front it lies
            property bool once: whole    // it had the whole screen before
            onWholeChanged: { if (whole) { once = true } Qt.callLater(windows.look) }
            property var unit: null      // null: not known yet, "": nobody can say
            property bool x11: false
            property int used: 0         // `turn`, when it was in front last
            readonly property bool active: !!model.IsActive
            onActiveChanged: { if (active) { used = ++windows.turn; if (once && !whole && windows.game(one)) { windows.again(win) } } Qt.callLater(windows.look) }
            onX11Changed: windows.look()
            function which(): void {     // KWin knows the machine of an X11 window, and of no other. The text comes in an object, which is never "false"
                const reply = DBus.SessionBus.asyncCall({ service: "org.kde.KWin", path: "/KWin", iface: "org.kde.KWin", member: "getWindowInfo", arguments: [new DBus.string(win)], signature: "(s)" });
                reply.finished.connect(() => { if (one && !reply.isError) { one.x11 = String(reply.value?.clientMachine ?? "") !== "" } });
            }
            function find(): void {
                const asked = pid;
                if (pid > 1 && windows.ask) { windows.ask("unit", { pid: pid }, answer => { if (one && one.pid === asked) { one.unit = answer.unit ?? "" } }) } else { unit = "" }
            }
            onPidChanged: find()
            Component.onCompleted: { find(); which(); if (active) { used = ++windows.turn } }
            onUnitChanged: { Qt.callLater(windows.count); Qt.callLater(windows.look) }
            onNameChanged: Qt.callLater(windows.count)
            onFullChanged: Qt.callLater(windows.count)
        }
        onItemAdded: { Qt.callLater(windows.count); Qt.callLater(windows.look) }
        onItemRemoved: { Qt.callLater(windows.count); Qt.callLater(windows.look) }
    }
}
