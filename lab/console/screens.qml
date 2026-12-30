// The screens of console mode on a PC that is made up (pc/): somebody presses buttons, windows open and close, and each case says what has to come of it. screens.py runs it.
import QtQuick
import QtTest
import tgos.pc
import org.kde.bluezqt as BluezQt
import org.kde.plasma.private.volume as PulseAudio

QtObject {
    id: all
    readonly property string mine: "org.tgos.Console"
    readonly property var wanted: Qt.application.arguments.slice(1).filter(word => !word.startsWith("seed="))
    readonly property int seed: +(Qt.application.arguments.find(word => word.startsWith("seed="))?.slice(5) ?? 1)
    property var m: null                 // Main.qml, a new one for each case
    property int n: -1
    property var names: Object.keys(cases).filter(name => !wanted.length || wanted.some(w => name.includes(w)))
    property var run: null
    property var until: null
    property real since: 0
    property var wrong: []
    property int bad: 0

    readonly property var games: [["steam:400", "Portal", "Steam"], ["steam:620", "Portal 2", "Steam"], ["heroic:gog:7", "Clay Street", "GOG"]].map(g => ({ id: g[0], name: g[1], store: g[2], last: 0, minutes: 0, size: 0, tall: "", wide: "", hero: "", logo: "" }))

    // --- what a person does, and what happens on the PC
    function held(): void { Pc.tell("org.tgos.Pad1", "Here", true); Pc.tell("org.tgos.Pad1", "Alone", true) }          // a controller that the service can have for itself
    function press(keys: string): void {
        for (const k of keys) {
            const way = { l: [-1, 0], r: [1, 0], u: [0, -1], d: [0, 1] }[k];
            if (way) { Pc.tell("org.tgos.Pad1", "Go", ...way) }
            else if (k === "A") { Pc.tell("org.tgos.Pad1", "Press", true); Pc.tell("org.tgos.Pad1", "Press", false) }
            else { Pc.tell("org.tgos.Pad1", "Key", { B: "back", X: "x", Y: "more", S: "start", C: "center", H: "switch" }[k]) }
        }
    }
    property bool fills: false           // the next window that opens fills the screen
    function open(name: string, pid: int, unit: string, behind: bool, title: var): void {        // a window opens, in front of everything unless it is BEHIND
        const answers = Pc.answers, known = answers.unit;
        Pc.answers = Object.assign({}, answers, { unit: v => v.pid === pid ? { unit: unit } : known ? known(v) : { unit: "" } });
        Pc.windows.append({ IsWindow: true, AppId: name, AppName: name, AppPid: pid, WinIdList: "win" + pid + "-" + Pc.windows.count, IsActive: false, IsFullScreen: fills, IsMaximized: false, IsMaximizable: false, IsFullScreenable: true, IsMinimized: false, StackingOrder: ++Pc.windows.layers, display: title ?? name, LauncherUrlWithoutIcon: "" });
        if (!behind) { inFront(name) }
    }
    function close(name: string): void { const at = Pc.windows.at(name); if (at >= 0) { Pc.windows.remove(at) } }
    function inFront(name: string): void { newest = name; Pc.windows.front(name); if (name === mine) { m.requestActivate() } else { elsewhere.requestActivate() } }
    property Connections raised: Connections { target: Pc; function onRaised(name: string): void { all.inFront(name) } }
    property Connections came: Connections { target: all.m; function onActiveChanged(): void { if (all.m.active) { all.newest = all.mine; Qt.callLater(all.first) } } }
    property string newest               // the window that was brought to the front last. Two in a row may both be on their way
    function first(): void { if (m?.active && newest === mine) { Pc.windows.front(mine) } }
    // Time goes by at once: everything that waits for a time that is over by then goes off, in its turn
    function timers(): var { return within(m, t => typeof t.interval === "number" && typeof t.triggered === "function", []) }
    function within(from: var, test: var, found: var): var {
        if (!from) { return found }
        if (test(from)) { found.push(from) }
        const inside = from.data;
        for (let i = 0; i < (inside?.length ?? 0); i++) { within(inside[i], test, found) }
        return found;
    }
    function pass(seconds: real): void {
        const at = new Map(), end = seconds * 1000;
        let now = 0;
        for (let i = 0; i < 1000; i++) {
            const here = timers().filter(t => t.running);
            for (const t of [...at.keys()]) { if (!here.includes(t)) { at.delete(t) } }
            for (const t of here) { if (!at.has(t)) { at.set(t, now + t.interval) } }
            const next = here.reduce((a, b) => a && at.get(a) <= at.get(b) ? a : b, null);
            if (!next || at.get(next) > end) { return }
            now = at.get(next);
            if (next.repeat) { at.set(next, now + Math.max(1, next.interval)) } else { at.delete(next); next.stop() }
            next.triggered();
        }
        say("time never ends");
    }
    function asked(what: string): var { return Pc.of("ask").filter(a => a[0] === what).map(a => a[1]) }
    function is(what: string, got: var, want: var): void { if (JSON.stringify(got) !== JSON.stringify(want)) { say(what + ": " + JSON.stringify(got) + " in place of " + JSON.stringify(want)) } }
    function say(what: string): void { wrong.push(what) }
    function toast(): string { return within(m, t => typeof t.say === "function" && typeof t.icon === "string", []).pop().text }        // the short word at the top. The one over a game comes before it
    function above(): string { return m.aboveItem.there ? m.aboveItem.message.text : "" }         // and the one over a game
    readonly property string at: m ? m.page + "/" + (m.over || "-") : ""

    // --- the cases. `yield` lets the screens go on for a moment, `yield ["what", () => ...]` waits until it is so
    readonly property var cases: ({
        "quitting a game closes its window and no other": function* () {
            yield* portal();
            press("C");
            yield ["the menu", () => at === "starting/menu" && m.active];
            press("X");
            yield* answer("end");
            yield ["the end of the game", () => Pc.windows.at("steam_app_400") < 0];
            is("asked to close", Pc.of("close"), [["steam_app_400"]]);
            is("still open", ["discord", "steam", "heroic"].filter(name => Pc.windows.at(name) < 0), []);
            yield* over("home/-");
            is("on the TV", Pc.of("front").pop(), [mine]);
        },
        "a question keeps its words while it fades out, also when what they were about is gone": function* () {
            yield* portal();
            press("C");
            yield ["the menu", () => at === "starting/menu" && m.active];
            press("X");
            const name = m.running.name;
            yield* moments();
            const title = parts(m.contentItem, p => p.text === `Quit ${name}?`)[0];
            yield* answer("end");
            yield* over("home/-");
            yield* moments();
            is("the name", title.text.includes(name), true);
        },
        "forcing a game to quit ends its program and no other": function* () {
            yield* portal();
            Pc.deaf = true;
            press("C");
            yield ["the menu", () => at === "starting/menu"];
            press("X");
            yield* answer("end");
            is("before it hangs", m.top.answers.map(a => a.what), ["close"]);
            pass(11);
            yield* answer("force");
            is("ended", asked("stop"), [{ pids: [11] }]);
        },
        "the window of a launcher is not the game": () => launcher("heroic:gog:7", ["heroic"], "app-heroic@1.service", "clay.exe"),
        "the windows of Steam are not the game": () => launcher("steam:400", ["steam", "steamwebhelper"], "app-steam@1.service", "steam_app_400"),
        "the center button and the button for back lead from the menu back to what was in front": function* () {
            yield* portal();
            for (const [name, key] of [["steam_app_400", "C"], ["steam_app_400", "B"], ["discord", "C"], ["discord", "B"]]) {
                if (name === "discord") { inFront(name); yield [name + " in front", () => !m.active] }
                press("C");
                yield ["the menu over " + name, () => at === "starting/menu" && m.active];
                press(key);
                yield [name + " again after " + key, () => !m.active];
                is("in front after " + key, [at, Pc.of("front").pop(), m.running.id], ["starting/-", [name], "steam:400"]);
            }
            is("asked to close", Pc.of("close"), []);
        },
        "a game that is still starting is not started twice, and another one can take its place": function* () {
            yield* pick("steam:400");
            press("B");
            is("home", [at, m.running?.id], ["home/-", "steam:400"]);
            press("A");
            is("the same game", [at, asked("play").length], ["starting/-", 1]);
            press("B");
            yield* pick("steam:620");
            yield* answer("end");
            is("the other one", [at, asked("play")], ["starting/-", [{ id: "steam:400" }, { id: "steam:620" }]]);
            press("B");
            pass(100);
            is("when it never opens", m.running, null);
        },
        "a game that doesn't start says so": function* () {
            Pc.answers = Object.assign({}, Pc.answers, { play: { error: "no" } });
            yield* pick("steam:400");
            is("told", [at, m.top.failed, m.running], ["starting/-", true, null]);
        },
        "a game that is open already is brought to the front, not started again": function* () {
            open("steam_app_400", 11, "app-steam-app400-7.scope", true);
            yield* moments();
            yield* pick("steam:400");
            pass(1);
            is("started", asked("play"), []);
            is("in front", [m.there, Pc.of("front")], [true, [["steam_app_400"]]]);
        },
        "a game that opens behind something is brought to the front": function* () {
            yield* pick("steam:400");
            open("steam_app_400", 11, "app-steam-app400-7.scope", true);
            yield ["its window", () => m.there];
            pass(1);
            is("in front", Pc.of("front"), [["steam_app_400"]]);
        },
        "only a window that belongs to it is the game": function* () {
            open("old.exe", 51, "app-heroic@1.service", true);
            yield* moments();
            is("the one that is open already", m.running?.name, "old.exe");
            yield* pick("steam:400");
            yield* answer("beside");
            open("steam_app_620", 52, "app-steam-app620-8.scope", true);
            open("discord", 53, "app-discord@1.service", true);
            yield* moments();
            is("another game and a voice chat", m.there, false);
            press("B");
            yield* pick("heroic:gog:7");
            yield* answer("end");
            yield* moments();
            is("one of the same launcher from before", m.there, false);
            pass(21);
            is("when nothing else has opened for a while", m.there, true);
        },
        "a window that nobody can place is the game that is starting": function* () {
            yield* pick("heroic:gog:7");
            open("clay", 54, "", true);
            yield* moments();
            is("there", m.there, true);
        },
        "a game that closes leads home, to where it stands there": function* () {
            yield* pick("library");
            press("rAA");
            const id = m.running.id;
            open("the game", 11, "app-steam-app" + id.slice(6) + "-7.scope");
            yield ["its window", () => m.there && !m.active];
            close("the game");
            yield* over("home/-");
            is("on the TV", m.active, true);
            is("the chosen one", m.top.row[m.top.index].id, id);
        },
        "a game that closes disturbs nobody who has gone on to something else": function* () {
            yield* portal();
            inFront("discord");
            close("steam_app_400");
            yield* over("home/-");
            is("in front", [m.active, Pc.windows.get(Pc.windows.at("discord")).IsActive], [false, true]);
            is("brought to the front", Pc.of("front").filter(f => f[0] === mine), []);
        },
        "a store is there again when a game that was started in it has closed": function* () {
            Pc.answers = Object.assign({}, Pc.answers, { launchers: { launchers: [{ id: "steam", name: "Steam", about: "" }] } });
            yield* pick("store");
            is("opened", [at, asked("launch")], ["starting/-", [{ id: "steam" }]]);
            open("steam", 22, "app-steam@1.service");
            yield ["Steam", () => m.there && !m.active];
            open("steam_app_620", 12, "app-steam-app620-8.scope");
            yield ["the game", () => m.running.id === "steam:620" && m.there];
            close("steam_app_620");
            yield* moments();
            pass(10);                                    // the service says by then that nothing of the game runs
            yield* moments();
            is("running", [at, m.running?.id], ["starting/-", "steam"]);
        },
        "the way to new games says what is missing, and asks when there is a choice": function* () {
            yield* pick("store");
            is("without a store there is a way to the desktop", [at, m.top.title, m.top.answers.map(a => a.text)], ["home/sure", "Get Steam first", ["Not now", "Desktop"]]);
            press("B");
            Pc.answers = Object.assign({}, Pc.answers, { launchers: { launchers: [{ id: "steam", name: "Steam", about: "" }, { id: "lutris", name: "Lutris", about: "" }] } });
            press("A");
            yield ["the choice between two", () => at === "home/choice"];
            press("dA");
            is("opened", asked("launch"), [{ id: "lutris" }]);
        },
        "a game that hasn't opened is given up in the menu over its launcher, and that one is in front again": function* () {
            open("steam", 22, "app-steam@1.service", true);
            for (const next of ["", "C"]) {              // and a press that comes before anything else has happened
                yield* over("home/-");
                yield* pick("steam:400");
                is("asked for", [at, m.running?.id, m.there], ["starting/-", "steam:400", false]);
                inFront("steam");
                yield ["the launcher", () => !m.active];
                press("C");
                yield ["the menu over it", () => at === "starting/menu" && m.active && m.visiting];
                press("X" + next);
                yield ["the launcher again", () => !m.active];
                is("given up" + next, [m.running, m.over, m.visiting], [null, "", false]);
                inFront(mine);
                yield ["ours", () => m.active];
            }
        },
        "a list of stores that comes late opens over nothing that somebody has gone on to": function* () {
            Pc.answers = Object.assign({}, Pc.answers, { launchers: { launchers: [{ id: "steam", name: "Steam", about: "" }, { id: "lutris", name: "Lutris", about: "" }] } });
            yield* portal();
            press("C");
            yield ["the menu", () => at === "starting/menu" && m.active];
            m.choose("home");
            yield* moments();
            const store = keys => { Pc.held = []; press(keys); const late = Pc.held; Pc.held = null; return () => late.shift()() };
            for (let i = 0; i < 9 && m.top.row[m.top.index].page !== "store"; i++) { press("r") }
            let comes = store("A");
            press("C");
            comes();
            yield* moments();
            is("the menu stays", [at, asked("launchers").length], ["home/menu", 1]);
            press("B");
            comes = store("AA");
            inFront("steam_app_400");
            yield ["the game", () => !m.active];
            comes();
            is("nothing opens behind the game", at, "home/-");
            press("H");
            yield ["what is open, over the game", () => at === "home/switch" && m.visiting];
            comes();
            yield* moments();
            is("it stays", [at, m.visiting, asked("launchers").length], ["home/switch", true, 3]);
            press("B");
            yield ["the game again", () => !m.active && !m.over];
        },
        "a program that somebody opened on the desktop can be quit from the menu": function* () {
            open("discord", 21, "app-discord@1.service");
            yield ["the program", () => !m.active];
            press("C");
            yield ["the menu", () => at === "home/menu" && m.active];
            is("what the menu is about", m.running?.name, "discord");
            press("X");
            yield* answer("end");
            yield ["its end", () => Pc.windows.at("discord") < 0];
            is("asked to close", Pc.of("close"), [["discord"]]);
        },
        "a list of games that isn't complete is read again, but not during a game": function* () {
            Pc.answers = Object.assign({}, Pc.answers, { games: { games: games, left_out: ["Steam"] } });
            m.read();
            yield* moments();
            const first = asked("games").length;
            pass(30);
            const then = asked("games").length;
            is("read again", then > first, true);
            yield* portal();
            const before = asked("games").length;
            pass(60);
            is("during the game", asked("games").length, before);
        },
        "a button counts only where it was pressed": function* () {
            const hold = down => Pc.tell("org.tgos.Pad1", "Press", down), before = Pc.did.length;
            hold(true); press("r"); hold(false);
            hold(true); Pc.tell("org.tgos.Pad1", "Key", "drop"); hold(false);          // the controller is gone
            hold(true); m.over = "menu"; hold(false);
            is("where we are", at, "home/menu");
            is("what was asked of the PC", Pc.did.slice(before), []);
        },
        "a second start brings console mode to the front, also over a game": function* () {
            yield* portal();
            Pc.tell("org.tgos.Console1", "Wanted");
            yield ["our screens", () => m.active];
            is("in front", Pc.of("front").pop(), [mine]);
        },
        "a controller whose battery is low is said once": function* () {
            Pc.tell("org.tgos.Pad1", "Battery", 60);
            is("at 60%", toast(), "");
            Pc.tell("org.tgos.Pad1", "Battery", 12);
            is("at 12%", toast(), "Your controller’s battery is low.");
        },
        "a second game waits until somebody has quit the first": function* () {
            yield* portal();
            press("C");
            yield ["the menu", () => at === "starting/menu" && m.active];
            press("B");
            yield ["the game again", () => !m.active];
            press("C");
            yield ["the menu once more", () => at === "starting/menu" && m.active];
            press("rA");
            is("home", at, "home/-");
            yield* pick("steam:620");
            is("asks first", at, "home/change");
            is("started by now", asked("play"), [{ id: "steam:400" }]);
            is("closed by now", Pc.of("close"), []);
            yield* answer("end");
            yield ["the end of the first", () => Pc.windows.at("steam_app_400") < 0];
            yield* moments();
            pass(10);
            yield ["the second", () => asked("play").length === 2];
            is("started", asked("play")[1], { id: "steam:620" });
        },
        "what is pressed in a game does nothing here, except for the center button": function* () {
            yield* portal();
            const before = Pc.did.length, was = at;
            press("BrrAYXSulAB");
            yield* moments();
            is("where we are", at, was);
            is("what was asked of the PC", Pc.did.slice(before), []);
            press("C");
            yield ["the menu", () => at === "starting/menu" && m.active];
        },
        "what is pressed in another program does not move the home screen or start a game": function* () {
            open("discord", 21, "app-discord@1.service");
            yield ["the other program", () => !m.active];
            const before = Pc.did.length, index = m.top.index;
            press("rrAYBXS");
            yield* moments();
            is("where we are", [at, m.top.index], ["home/-", index]);
            is("what was asked of the PC", Pc.did.slice(before), []);
        },
        "every button is heard while our screens are in front, and only the center button in a game": function* () {
            is("at home", Pc.listening, "all");
            yield* portal();
            is("in the game", Pc.listening, "center");
            press("C");
            yield ["the menu", () => m.active];
            is("in the menu", Pc.listening, "all");
        },
        "the controller works again after the service has ended": function* () {
            Pc.service = false;
            Pc.listening = "";
            yield* moments();
            pass(3);
            is("asked for it again", Pc.listening, "all");
            Pc.service = false;
            Pc.listening = "";
            Pc.service = true;               // something else has started it
            yield* moments();
            is("said again how much to tell", Pc.listening, "all");
        },
        "from everywhere the button for back leads home": function* () {
            for (const [there, from] of [["library", "library/-"], ["settings", "settings/-"]]) {
                yield* pick(there);
                is(there, at, from);
                press("B");
                is("back from " + there, at, "home/-");
            }
            yield* pick("library");
            press("A");
            is("the page of a game", at, "game/-");
            press("B");
            is("back from the page of a game", at, "library/-");
            press("BA");
            is("in the library again", at, "library/-");
            press("B");
            yield* pick("steam:400", "Y");
            is("the page of a game from home", at, "game/-");
            press("B");
            is("back from it", at, "home/-");
            press("SrA");
            is("the library from the menu", at, "library/-");
            press("BS");
            is("the menu", at, "home/menu");
            press("B");
            is("back from the menu", at, "home/-");
            press("B");
            is("back at home", at, "home/-");
        },
        "a new picture that nobody confirms goes back, and nothing hides the question": function* () {
            yield* picture();
            press("C");
            is("after the center button", at, "settings/keep");
            pass(10);
            is("after ten seconds", [at, asked("back").length], ["settings/keep", 0]);
            pass(6);
            is("after sixteen", [at, asked("back").length, asked("keep").length], ["settings/-", 1, 0]);
            yield* picture();
            press("B");
            is("after the button for back", [at, asked("back").length], ["settings/-", 2]);
            yield* picture();
            yield* answer("keep");
            is("after a yes", [at, asked("back").length, asked("keep").length], ["settings/-", 2, 1]);
            pass(20);
            is("later", asked("back").length, 2);
        },
        "the PC sleeps, and nothing else": function* () {
            press("SddddddA");               // the last line of the menu
            is("the question", at, "home/power");
            press("B");
            is("back from it", at, "home/menu");
            press("ddddddA");
            yield* answer("cancel");
            is("after a no", [at, Pc.of("sleep").length], ["home/menu", 0]);
            press("ddddddA");
            yield* answer("sleep");
            is("asked of the PC", [at, ...["sleep", "off", "restart"].map(what => Pc.of(what).length)], ["home/-", 1, 0, 0]);
        },
        "the desktop is there after a yes": function* () {
            press("SrrA");
            is("the question", at, "home/sure");
            press("A");
            yield* moments();
            is("after a no", [at, quits], ["home/-", 0]);
            press("SrrAB");
            yield* moments();
            is("after the button for back", [at, quits], ["home/-", 0]);
            press("SrrA");
            yield* answer("go");
            ends = 1;
        },
        "the PC turns off without KDE's own question, and our window goes last": function* () {
            open("kate", 41, "app-org.kde.kate@1.service", true);
            yield ["the other program", () => m.others.length === 1];
            press("S");
            m.choose("power");
            yield* answer("off");
            is("turned off", Pc.of("off"), [["at once"]]);
            m.close();                       // KWin asks every window
            is("our window while a program is still open", [m.visible, quits], [true, 0]);
            yield* question();
            press("A");                      // Go back
            is("said to KWin", Pc.of("notice"), [[7, "stop"]]);
            yield* moments();
            is("where that leads", [m.over === "leaving", m.visible], [false, true]);
            is("in front, with whatever it asks", Pc.of("front").pop(), ["kate"]);
        },
        "a program that opens after KWin has asked holds nothing up": function* () {
            open("kate", 41, "app-org.kde.kate@1.service", true);
            yield ["the other program", () => m.others.length === 1];
            m.leave("off");
            m.close();
            open("witcher.exe", 42, "app-heroic@1.service", true);
            yield* moments();
            is("holds it up", [m.others, quits], [["kate"], 0]);
            ends = 1;
            close("kate");
            yield ["the end of console mode", () => quits === 1];
        },
        "somebody lets the PC restart although a program doesn't close": function* () {
            open("kate", 41, "app-org.kde.kate@1.service", true);
            yield ["the other program", () => m.others.length === 1];
            press("S");
            m.choose("power");
            yield* answer("restart");
            is("restarts", Pc.of("restart"), [["at once"]]);
            m.close();
            yield* question();
            press("C");
            is("after the center button", at, "home/sure");
            yield* answer("go");
            is("said to KWin", Pc.of("notice"), [[7, "go on"]]);
            is("where that leads", m.over, "leaving");
            close("kate");
            ends = 1;
        },
        "KWin's question about what doesn't close never stands on the answer that somebody chose in another one": function* () {
            open("kate", 41, "app-org.kde.kate@1.service", true);
            yield ["the other program", () => m.others.length === 1];
            m.leave("off");
            m.close();
            yield* moments();
            m.asks.desktop();
            press("r");
            is("the second answer of another question", m.top.index, 1);
            Pc.notices.append({ notificationId: 7, urgency: 4, summary: "", body: "The following applications did not close:\nkate", desktopEntry: "", hints: { "x-kde-eventId": "cancellogout" }, actionNames: { 0: "stop", 1: "go on", length: 2 } });
            yield ["KWin's question", () => !!m.top.request?.held];
            press("A");
            is("said to KWin", Pc.of("notice"), [[7, "stop"]]);
        },
        "the notices are asked for again when Plasma has ended and is back": function* () {
            m.shell = false;             // the desktop is still copying something, so it stays
            Pc.plasma = true;
            yield* moments();
            const times = Pc.of("RegisterWatcher").length;
            Pc.plasma = false;
            yield* moments();
            Pc.plasma = true;
            yield* moments();
            is("signed up again", Pc.of("RegisterWatcher").length, times + 1);
        },
        "an urgent notice waits until nothing else asks, and is closed where it came from": function* () {
            press("S");
            Pc.notices.append({ notificationId: 9, urgency: 4, summary: "The disk is full", body: "Make <b>room</b>.", desktopEntry: "", hints: {}, actionNames: { length: 0 } });
            yield* moments();
            pass(5);
            is("over the menu", at, "home/menu");
            press("B");
            pass(1);
            is("then", [at, m.top.title, m.top.text], ["home/notice", "The disk is full", "Make room."]);
            press("A");
            is("a press that was meant for what was there before", at, "home/notice");
            const since = Date.now();
            yield ["a moment to read it", () => Date.now() - since > 620];
            press("A");
            is("told", [at, Pc.of("CloseNotification")], ["home/-", [[9]]]);
        },
        "a notice in the menu opens what it is about, also over a game": function* () {
            const send = (id, title, hints) => Pc.notices.append({ notificationId: id, urgency: 2, summary: title, body: "All of its words.", applicationName: "Updates", desktopEntry: "org.kde.it", hints: hints, actionNames: { length: 0 } });
            const waits = () => m.noticesItem.kept.map(n => n.title), word = () => m.top.hints.map(h => h.button);
            yield* portal();
            held();
            yield* moments();
            m.shell = true;
            yield* moments();
            Pc.did = [];
            send(20, "Zero", {}); send(21, "First", {}); send(22, "Second", { way: "page updates" });
            yield* moments();
            press("C");
            yield ["the menu over the game", () => m.floats && m.over === "menu"];
            m.choose("notes"); yield* moments();
            is("all of them, over the game", [m.over, m.floats, m.top.list.map(n => [n.title, n.text, n.from, n.way])], ["notes", true, [["Second", "All of its words.", "Updates", "page updates"], ["First", "All of its words.", "Updates", ""], ["Zero", "All of its words.", "Updates", ""]]]);
            is("what the buttons do on one that opens", word(), ["yes", "cross", "no"]);
            press("B"); yield* moments();
            is("back to the menu", [m.over, m.floats], ["menu", true]);
            m.choose("notes"); yield* moments(); press("d");
            is("and on one that leads nowhere", [m.top.one.title, word()], ["First", ["cross", "no"]]);
            press("A"); yield* moments();
            is("a press does nothing there", [m.over, waits().length], ["notes", 3]);
            press("X"); yield* moments();
            is("cleared, and the light is on the one in its place", [m.over, m.floats, waits(), m.top.one.title, Pc.of("CloseNotification")], ["notes", true, ["Second", "Zero"], "Zero", [[21]]]);
            press("u"); press("A"); yield* moments();
            is("opened", [Pc.of("go"), Pc.of("CloseNotification"), m.over, m.visiting], [[["page updates"]], [[21], [22]], "", false]);
            is("and says so", toast(), "Opening Updates…");
            send(23, "Third", { way: "default" });
            yield* moments();
            press("S"); m.choose("notes"); yield* moments(); press("A"); yield* moments();
            is("its program hears it before the notice is closed", [Pc.of("notice"), Pc.of("expect"), Pc.of("CloseNotification").length, waits()], [[[23, "default"]], [["org.kde.it"]], 2, ["Zero"]]);
            pass(1.1);
            is("closed", Pc.of("CloseNotification").pop(), [23]);
        },
        "the notices in the menu are cleared together, and the menu is there again": function* () {
            m.shell = true;
            yield* moments();
            for (let i = 1; i <= 12; i++) { Pc.notices.append({ notificationId: i, urgency: 2, summary: "Notice " + i, body: i % 3 ? "Short." : "It has many words, so many that they need more than one line on the card, and then some more. ".repeat(9), applicationName: "Mail", desktopEntry: "", hints: {}, actionNames: { length: 0 } }) }
            yield* moments();
            press("S"); m.choose("notes"); yield* moments();
            const port = within(m.top, c => c.clip === true, [])[0], cards = () => within(m.top, c => c.id_ !== undefined && c.gone === false && c.here !== undefined, []);
            for (let i = 0; i < 12; i++) {
                pass(1);
                const mine = cards().filter(c => c.here);
                is("one is lit, and all of it can be seen: " + i, [mine.length, mine[0].y >= 0, mine[0].y + mine[0].height <= port.height + 0.5], [1, true, true]);
                press("d");
            }
            is("the line for all of them", [m.top.at, cards().filter(c => c.here).length], [-2, 0]);
            const tops = cards().map(c => [c.y, c.height]).sort((a, b) => a[0] - b[0]);
            is("none lies over another", tops.every((c, i) => !i || Math.abs(c[0] - tops[i - 1][0] - tops[i - 1][1] - 12) < 0.5), true);
            Pc.notices.append({ notificationId: 13, urgency: 2, summary: "Notice 13", body: "", applicationName: "Mail", desktopEntry: "", hints: {}, actionNames: { length: 0 } });
            yield* moments(); pass(1);
            const low = Math.max(...cards().map(c => c.y + c.height));
            is("another one comes, and the last of them still ends above that line", [m.top.at, cards().length, Math.abs(low - port.height + 6) < 7], [-2, 13, true]);
            press("A"); yield* moments();
            is("all are closed", [Pc.of("CloseNotification").length, m.noticesItem.kept.length], [13, 0]);
            is("and the menu is there again", m.over, "menu");
        },
        "of the notices that are not urgent only our own are told": function* () {
            const notice = (id, name) => Pc.notices.append({ notificationId: id, urgency: 2, summary: name, body: "", desktopEntry: name, hints: {}, actionNames: { length: 0 } });
            notice(3, "org.mozilla.firefox");
            yield* moments();
            pass(1);
            is("a browser's", at, "home/-");
            notice(4, "org.tgos.Warnings");
            yield* moments();
            pass(1);
            is("ours", [at, m.top.title], ["home/notice", "org.tgos.Warnings"]);
        },
        "a wrong password is not kept": function* () {
            yield* wifi();
            is("joins", Pc.of("join"), [["/ap/1", "wrong password"]]);
            Pc.networks.setProperty(0, "Uuid", "u-1");
            Pc.networks.setProperty(0, "ConnectionPath", "/saved/1");
            yield* moments();
            Pc.radio.connectionActivationFailed("/saved/1", "no secrets");
            yield* moments();
            is("forgets", Pc.of("forget"), [["/saved/1"]]);
        },
        "the right password is kept": function* () {
            yield* wifi();
            Pc.networks.setProperty(0, "Uuid", "u-1");
            Pc.networks.setProperty(0, "ConnectionPath", "/saved/1");
            Pc.networks.setProperty(0, "ConnectionState", 2);
            yield* moments();
            pass(60);
            is("forgets", Pc.of("forget"), []);
        },
        "nobody searches over Bluetooth while a game is in front": function* () {
            yield* pick("settings");
            press("dr");
            yield* moments();
            press("A");
            is("searches", [Pc.of("search").length, Pc.of("search ends").length], [1, 0]);
            open("steam_app_620", 12, "app-steam-app620-8.scope");
            yield ["the game", () => !m.active];
            is("in the game", [Pc.of("search").length, Pc.of("search ends").length], [1, 1]);
        },
        "nobody looks around for networks while a game is in front": function* () {
            yield* portal();
            press("C");
            yield ["the menu", () => at === "starting/menu" && m.active];
            m.choose("settings");
            yield* moments();
            const first = Pc.of("scan").length;
            pass(25);
            is("looks around in the settings", first > 0 && Pc.of("scan").length > first, true);
            const before = Pc.of("scan").length;
            inFront("steam_app_400");
            yield ["the game", () => !m.active];
            pass(60);
            is("while the game is in front", Pc.of("scan").length, before);
        },
        "a press that was meant for a game that has just closed starts nothing": function* () {
            yield* portal();
            close("steam_app_400");
            yield* over("home/-");
            press("A");
            is("started", asked("play").length, 1);
            yield* pick("settings");         // its first press is refused, too
            const since = Date.now();
            yield ["a second", () => Date.now() - since > 1050];
            press("A");
            yield* moments();
            is("a press after that", at === "starting/-" || at === "settings/-", true);
        },
        "a press counts at once where no game was in front": function* () {
            yield* portal();
            press("C");
            yield ["the menu", () => at === "starting/menu" && m.active];
            m.choose("library");
            close("steam_app_400");
            yield* over("library/-");
            is("the game has ended", m.running, null);
            press("A");
            is("opens the page of a game", at, "game/-");
        },
        "a real keyboard writes and deletes": function* () {
            let got = "";
            const sheet = within(m, t => typeof t.typed === "function", [])[0];
            m.asks.type({ title: "Name", secret: false }, text => got = text);
            for (const [key, text] of [[Qt.Key_A, "a"], [Qt.Key_C, "c"], [Qt.Key_Delete, "\x7f"], [Qt.Key_B, "b"], [Qt.Key_C, "c"], [Qt.Key_Backspace, "\b"], [Qt.Key_Shift, ""]]) { sheet.typed(key, text, false) }
            sheet.typed(Qt.Key_Return, "\r", false);
            is("written", got, "ab");
        },
        "a store that can't be asked for is not a store that is missing": function* () {
            Pc.answers = Object.assign({}, Pc.answers, { launchers: { error: "no answer" } });
            yield* pick("store");
            yield* moments();
            is("said", words(), "That didn’t work.");
            Pc.answers = Object.assign({}, Pc.answers, { launchers: { launchers: [] } });
            press("A");
            yield* moments();
            is("said without a store", m.top.title, "Get Steam first");
        },
        "of two games of one launcher each keeps its name, and quitting one leaves the other": function* () {
            m.take({ games: games.concat({ id: "heroic:gog:8", name: "Hill Street", store: "GOG", last: 0, minutes: 0, size: 0, tall: "", wide: "", hero: "", logo: "" }), left_out: [] });
            yield* pick("heroic:gog:7");
            press("B");
            yield* pick("heroic:gog:8");
            is("asks first", at, "home/change");
            yield* answer("end");
            open("a.exe", 31, "app-heroic@1.service", false, "Clay Street (64-bit)");
            yield ["the first after all", () => m.running?.id === "heroic:gog:7"];
            open("b.exe", 32, "app-heroic@1.service", false, "Hill Street");
            yield* moments();
            press("C");
            yield ["the menu", () => m.over === "menu" && m.active];
            is("the menu is for the one in front", [m.running.name, m.two], ["Hill Street", true]);
            m.choose("power");
            is("named", m.top.title, "Hill Street and another game are still running");
            press("BX");
            yield* answer("end");
            yield ["the end of that one", () => Pc.windows.at("b.exe") < 0];
            is("asked to close", Pc.of("close"), [["b.exe"]]);
            yield* moments();
            pass(10);
            yield ["the other one", () => m.running?.id === "heroic:gog:7"];
        },
        "a game that is open already is the running one, and is not started again": function* () {
            open("clay.exe", 31, "app-heroic@1.service", true, "Clay Street");
            yield ["the game", () => m.running?.id === "heroic:gog:7"];
            yield* pick("heroic:gog:7");
            yield* moments();
            is("started", asked("play"), []);
            is("in front", Pc.of("front").pop(), ["clay.exe"]);
        },
        "a game that was open first gets its name when the list of games is read": function* () {
            Pc.answers = Object.assign({}, Pc.answers, { games: () => null });
            m.destroy();
            opens();
            open("clay.exe", 31, "app-heroic@1.service", true, "Clay Street");
            yield* moments();
            is("before that", [m.unseen !== "", m.running], [true, null]);
            m.take({ games: games, left_out: [] });
            yield ["the game", () => m.running?.id === "heroic:gog:7"];
        },
        "a program from Steam that is open keeps no game from starting": function* () {
            open("com.obsproject.studio", 31, "app-steam-app1905180-77.scope", true, "OBS");
            yield ["the program", () => !!m.running];
            yield* pick("steam:400");
            is("asks first", at, "home/change");
            yield* answer("beside");
            yield* moments();
            is("started", asked("play"), [{ id: "steam:400" }]);
            is("closed", Pc.of("close"), []);
        },
        "the desktop can be seen when a game fills the screen": function* () {
            fills = true;
            yield* portal();
            fills = false;
            press("C");
            yield ["the menu", () => at === "starting/menu" && m.active];
            is("in the menu", m.top.rows.includes("desktop"), true);
            for (let i = 0; i < 9 && m.top.row !== "desktop"; i++) { press("d") }
            press("A");
            is("asks first", at, "starting/sure");
            press("B");
            is("and back", at, "starting/menu");
            m.choose("desktop");
            yield* answer("go");
            yield ["the desktop", () => Pc.of("minimize").length > 0];
            is("out of the way", Pc.of("minimize").map(w => w[0]).sort(), ["discord", "heroic", "steam", "steam_app_400"]);
            is("closed", Pc.of("close"), []);
            pass(1);
            ends = 1;
            yield ["the end of console mode", () => quits === 1];
        },
        "only programs that KWin asks to close hold up a restart": function* () {
            Pc.x11 = ["win22-1"];
            open("steam", 22, "app-steam@1.service", true);
            yield* moments();
            is("Steam in an X11 window", m.others, []);
            open("kate", 41, "app-org.kde.kate@1.service", true);
            yield ["the other program", () => m.others.length === 1];
            is("holds it up", m.others, ["kate"]);
        },
        "a restart that somebody calls off on the desktop leaves the screens as they are": function* () {
            open("kate", 41, "app-org.kde.kate@1.service", true);
            yield ["the other program", () => m.others.length === 1];
            m.leave("restart");
            m.close();
            yield* question();
            Pc.notices.remove(0);
            yield* moments();
            is("where that leads", at, "home/-");
            close("kate");
            yield* moments();
            is("ended", quits, 0);
        },
        "the center button while console mode opens is not for console mode itself": function* () {
            elsewhere.requestActivate();
            yield ["another window for Qt", () => !m.active];
            Pc.windows.front(mine);          // KDE says it first
            press("C");
            is("what it is for", [m.over, m.running, m.visiting], ["menu", null, false]);
            yield* moments();
        },
        "holding the center button in a game shows what is open, and a press leads to it": function* () {
            yield* portal();
            const opened = Pc.of("front").length;
            press("H");
            yield ["what is open", () => at === "starting/switch" && m.active];
            is("in the order of their last use", m.top.cards.map(c => c.name), ["Portal", "heroic", "steam", "discord"]);
            is("what the controller is on", m.top.card.name, "heroic");
            press("B");
            yield ["the game again", () => !m.active];
            is("in front", Pc.of("front").pop(), ["steam_app_400"]);
            press("H");
            yield ["what is open", () => m.over === "switch" && m.active];
            yield* moments();
            is("what a screen reader takes for hidden", parts(m.top, p => typeof p.here === "boolean" && !(p.width > 0 && p.height > 0)).map(p => p.name), []);
            press("rr");
            is("two to the right", [m.top.card.name, m.top.card.below], ["discord", "Needs a mouse"]);
            press("A");
            yield ["the voice chat", () => !m.active];
            is("in front now", Pc.of("front").pop(), ["discord"]);
            is("closed or started by that", [Pc.of("close"), asked("play").length, m.running?.id], [[], 1, "steam:400"]);
            press("H");
            yield ["what is open", () => m.over === "switch" && m.active];
            is("the order then", m.top.cards.map(c => c.name), ["discord", "Portal", "heroic", "steam"]);
            press("A");
            yield ["the game", () => !m.active];
            is("in front at last", [Pc.of("front").pop(), m.page], [["steam_app_400"], "starting"]);
        },
        "home and the desktop are at the end of what is open": function* () {
            yield* portal();
            press("H");
            yield ["what is open", () => m.over === "switch" && m.active];
            press("rrrrrr");
            is("the last one", m.top.key, "desktop");
            press("A");
            is("asks first", at, "starting/sure");
            press("B");
            is("and back, on the same card", [at, m.top.key], ["starting/switch", "desktop"]);
            press("lA");
            is("home", [at, m.visiting], ["home/-", false]);
            is("the game goes on", [m.running?.id, Pc.of("close")], ["steam:400", []]);
        },
        "what is open can be closed there, and a game only after a question": function* () {
            yield* portal();
            press("H");
            yield ["what is open", () => m.over === "switch" && m.active];
            press("rrX");
            yield ["its end", () => Pc.windows.at("discord") < 0];
            is("asked to close", Pc.of("close"), [["discord"]]);
            yield* moments();
            is("the cards that are left", [at, m.top.cards.map(c => c.name)], ["starting/switch", ["Portal", "heroic", "steam"]]);
            is("the controller is on a card that is there", ["home", "win22-1", "win23-2"].includes(m.top.key), true);
            press("lllll");
            is("the game's card", m.top.card.name, "Portal");
            press("X");
            is("asks first", at, "starting/change");
            press("B");
            is("a no leads back here", [at, m.top.card.name], ["starting/switch", "Portal"]);
            press("X");
            is("closed by now", Pc.of("close").length, 1);
            yield* answer("end");
            yield ["the end of the game", () => Pc.windows.at("steam_app_400") < 0];
        },
        "whatever could be a game is closed there only after a question": function* () {
            fills = true;
            open("a film", 61, "app-org.mozilla.firefox@1.service", true);
            fills = false;
            open("clay", 62, "app-heroic@1.service", true);
            open("setup.exe", 63, "app-lutris@1.service", true);
            open("steam_app_default", 66, "app-faugus@1.service", true);
            open("nobody knows", 64, "", true);
            open("kate", 65, "app-org.kde.kate@1.service", true);
            yield* moments();
            m.running = null;
            press("H");
            const names = m.top.cards.map(c => c.name);
            is("what is open", names, ["kate", "nobody knows", "steam_app_default", "setup.exe", "clay", "a film"]);
            for (const name of names.slice(1)) {
                press("r");
                is("on", m.top.card.name, name);
                press("X");
                is(name + ": asks first", [at, Pc.of("close").length, m.top.answers[1].text], ["home/sure", 0, name === "clay" || name === "setup.exe" ? "Quit game" : "Quit"]);
                press("A");
                is(name + ": a no leads back to it", [at, m.top.card.name], ["home/switch", name]);
            }
            press("XrA");
            is("a yes closes it, and stays here", [Pc.of("close"), at], [[["a film"]], "home/switch"]);
        },
        "a program that asks something first stays among what is open": function* () {
            open("kate", 41, "app-org.kde.kate@1.service", true);
            yield* moments();
            Pc.deaf = true;
            press("HX");
            is("asked to close", Pc.of("close"), [["kate"]]);
            press("XA");
            is("asked again, or left", [Pc.of("close").length, at], [1, "home/switch"]);
            pass(6);
            yield* moments();
            is("still open", [m.top.cards.length, Object.keys(m.top.stuck).length, Object.keys(m.top.closing).length], [1, 1, 0]);
            press("A");
            is("leads there", [m.over, Pc.of("front").pop()], ["", ["kate"]]);
        },
        "windows that open and close meanwhile move nothing under the controller": function* () {
            for (let i = 0; i < 9; i++) { open("app" + i, 50 + i, "app-a" + i + "@1.service", true) }
            yield* moments();
            press("H");
            is("the newest first", [m.top.cards.length, m.top.card.name], [9, "app8"]);
            press("rrr");
            is("on", m.top.card.name, "app5");
            close("app7");
            yield* moments();
            is("after one before it has closed", m.top.card.name, "app5");
            pass(1);
            is("and gone", m.top.card.name, "app5");
            open("another", 70, "app-b@1.service", true);
            yield* moments();
            is("after another has opened", m.top.card.name, "app5");
            close("app5");
            yield* moments();
            is("after this one has closed", m.top.card.name, "app4");
            pass(1);
            press("rrrrrrrrrrrrrrr");
            is("the last", m.top.key, "desktop");
            for (const name of ["app0", "app1", "app2", "app3", "app4", "app6", "app8", "another"]) { close(name) }
            yield* moments();
            pass(1);
            is("nothing open", [at, m.top.cards.length, m.top.key], ["home/switch", 0, "desktop"]);
            press("lA");
            is("home", at, "home/-");
        },
        "over a game the menu and all that comes from it take nothing away from it, neither the screen nor the keys": function* () {
            yield* portal();
            held();
            yield* moments();
            Pc.did = [];
            const still = what => is(what, [m.active, Pc.of("front"), Pc.windows.get(Pc.windows.at("steam_app_400")).IsActive], [false, [], true]);
            press("C");
            yield ["the menu", () => at === "home/menu" || at === "starting/menu"];
            is("the controller is ours alone", [m.floats, Pc.listening, m.face, m.behind], [true, "hold", "menu", false]);
            yield ["it can be seen", () => m.top.visible];
            m.choose("settings");
            yield ["the settings over it", () => m.top.sections && m.laid && m.floats];
            press("B");
            yield ["the menu again", () => m.over === "menu"];
            press("H");
            yield ["what is open", () => m.over === "switch" && m.top.cards.length > 1];
            press("B");
            press("CX");
            yield ["the question", () => m.over === "change"];
            press("B");
            const lid = within(m, w => w.place !== undefined && w.open !== undefined && w.there !== undefined, [])[0], blinks = [], note = () => blinks.push(lid.open);
            lid.openChanged.connect(note);
            press("B");
            yield ["everybody's again", () => !m.floats && Pc.listening === "center"];
            is("it goes out where it was", [m.fades, m.over, m.visiting], [true, "", false]);
            still("the game has heard of nothing");
            pass(1);
            yield* moments();
            is("and is alone", [m.fades, m.behind], [false, true]);
            is("our window went once", blinks, [false]);
            lid.openChanged.disconnect(note);
            press("CC");
            press("C");
            yield* moments();
            is("three presses at once", [m.floats, m.over], [true, "menu"]);
            press("A");
            yield ["keep playing", () => !m.floats];
            still("nor of that");
        },
        "a TV that is turned off while the menu lies over a game takes the menu along, and nobody else's buttons": function* () {
            yield* portal();
            held();
            yield* moments();
            press("C");
            yield ["over the game", () => m.floats && m.over === "menu"];
            const lid = within(m, w => w.place !== undefined && w.open !== undefined && w.there !== undefined, [])[0];
            within(lid, w => w !== lid && typeof w.close === "function" && w.flags !== undefined, [])[0].close();       // as KWin does it with every window of a screen that goes
            yield ["the controller is the game's", () => !m.floats && Pc.listening === "center" && !m.active];
            press("X");
            yield* moments();
            is("nobody quits it", m.over === "change", false);
            press("C");
            yield ["the menu again", () => m.floats && m.over === "menu" && lid.place.Window.window.visible];
        },
        "somebody types on a real keyboard into a text field of ours over a game": function* () {
            yield* portal();
            held();
            yield* moments();
            press("C");
            yield ["over the game", () => m.floats && m.over === "menu"];
            m.choose("settings");
            yield ["the settings over it", () => m.laid && m.floats];
            m.asks.type({ title: "Password", secret: true, least: 8, most: 63 }, () => { });
            yield ["our window has the keys, and not the game", () => m.active && !m.floats && m.over === "typing"];
            press("B");
            yield* moments();
            press("BB");
            yield ["the game has them again", () => !m.active && m.covered && !m.over];
        },
        "the last controller goes while the menu lies over a game, and a keyboard can close it": function* () {
            yield* portal();
            held();
            yield* moments();
            press("C");
            yield ["over the game", () => m.floats && m.over === "menu"];
            Pc.tell("org.tgos.Pad1", "Alone", false);
            yield* moments();
            is("it may come back at once", [m.floats, m.active], [true, false]);
            Pc.tell("org.tgos.Pad1", "Here", false);
            yield ["our window has the keys", () => m.active && !m.floats && m.over === "menu"];
        },
        "a game that leaves the full screen each time it gets it is left alone in the end": function* () {
            m.windowsItem.fills = true;
            open("steam_app_400", 44, "app-steam-app400-7.scope", true);
            const row = () => Pc.windows.at("steam_app_400"), asked = () => Pc.of("full").length;
            Pc.windows.setProperty(row(), "IsFullScreen", true);
            inFront("steam_app_400");
            yield* moments();
            Pc.windows.setProperty(row(), "IsFullScreen", false);
            const leaves = function* () {
                for (let i = 0; i < 12; i++) {
                    pass(3);
                    yield* moments();
                    if (!Pc.windows.get(row()).IsFullScreen) { continue }
                    Pc.windows.setProperty(row(), "IsActive", false);
                    Pc.windows.setProperty(row(), "IsFullScreen", false);
                    yield* moments();
                    Pc.windows.setProperty(row(), "IsActive", true);
                    yield* moments();
                }
            };
            Pc.did = [];
            yield* leaves();
            is("asked a few times", [asked() > 3, asked() < 8], [true, true]);
            pass(11);
            yield* moments();
            Pc.did = [];
            Pc.windows.setProperty(row(), "IsActive", false);
            yield* moments();
            Pc.windows.setProperty(row(), "IsActive", true);
            yield* moments();
            pass(3);
            yield* moments();
            is("and later, when somebody comes back to it, again", asked(), 1);
        },
        "from the menu over a game it goes home, to another program and to the end of the game, each with our window in its place": function* () {
            yield* portal();
            held();
            yield* moments();
            const floats = function* (key) { press(key); yield ["over the game", () => m.floats && m.over !== ""] };
            yield* floats("C");
            m.choose("home");
            yield ["home", () => m.active && !m.floats && !m.clear && at === "home/-" && Pc.listening === "all"];
            inFront("steam_app_400");
            yield ["the game again", () => !m.active && m.covered && m.clear];
            yield* floats("H");
            Pc.did = [];
            m.goTo(m.top.cards.find(c => c.key.startsWith("win21")).key);
            yield ["the other program", () => !m.floats && m.windowsItem.foremost?.name === "discord"];
            is("ours lies between the two", Pc.of("front"), [[mine], ["discord"]]);
            is("and shows no page", [m.clear, m.active], [true, false]);
            inFront("steam_app_400");
            yield* moments();
            yield* floats("C");
            open("discord-call", 24, "app-discord@1.service");
            yield ["a window that opens meanwhile is in front, and has the buttons", () => !m.floats && m.behind && Pc.listening === "center"];
            close("discord-call");
            inFront("steam_app_400");
            yield* moments();
            yield* floats("C");
            Pc.tell("org.tgos.Pad1", "Alone", false);
            press("B");
            yield ["back", () => !m.floats];
            press("C");
            yield ["with a controller that can't be held our window is in front, as over any other program", () => m.active && !m.floats && m.over === "menu"];
            press("B");
            yield ["and back", () => !m.active && m.covered];
            held();
            yield* floats("C");
            close("steam_app_400");
            inFront(mine);
            yield ["the game has closed under it", () => !m.floats && m.active];
            yield* over("home/menu");
        },
        "a game that has left the full screen has plain ground behind it, and gets the screen back": function* () {
            m.windowsItem.fills = true;
            open("discord", 21, "app-discord@1.service", true);
            inFront("discord");
            yield* moments();
            open("steam_app_400", 44, "app-steam-app400-7.scope", true);
            const row = () => Pc.windows.at("steam_app_400"), small = () => Pc.windows.setProperty(row(), "IsFullScreen", false);
            Pc.windows.setProperty(row(), "IsFullScreen", true);
            inFront("steam_app_400");
            yield ["the game", () => !m.active && m.clear];
            press("C");
            yield ["the menu", () => m.active && m.over === "menu"];
            is("the game behind it", m.glass, true);
            small();
            yield ["not the other program", () => !m.glass];
            Pc.did = [];
            press("B");
            yield ["back", () => !m.active && m.windowsItem.foremost?.name === "steam_app_400"];
            pass(2);
            is("the screen is its own again", Pc.of("full"), [["steam_app_400"]]);
            inFront("discord");
            yield* moments();
            small();
            inFront("steam_app_400");
            yield* moments();
            Pc.did = [];
            pass(0.5);
            yield* moments();
            is("ours goes between the two", Pc.of("front"), [[mine], ["steam_app_400"]]);
            is("and shows no page", [m.clear, m.windowsItem.bare(m.windowsItem.foremost)], [true, false]);
            pass(2);
            is("and it is full each time it is back", Pc.of("full"), [["steam_app_400"]]);
            small();
            yield* moments();
            pass(5);
            is("somebody makes it smaller", Pc.of("full").length, 1);
        },
        "a window that asks for a password can't get lost behind our screens": function* () {
            open("steam_app_400", 44, "app-steam-app400-7.scope");
            yield ["the game", () => !m.active && m.clear];
            for (const name of ["plasmashell", "krunner"]) { open(name, 60, "", true) }
            for (const name of ["org.kde.polkit-kde-authentication-agent-1", "ksshaskpass", "xdg-desktop-portal-kde"]) {
                open(name, 60, "", true);
                inFront(name);
                yield [name, () => !m.active && m.windowsItem.foremost?.name === name];
                is("it alone has the buttons", [m.asking, m.glass], [true, true]);
                press("C");
                yield ["the menu over it", () => m.active && at === "home/menu"];
                is("and the game behind both", [m.visiting, m.glass, m.under?.name], [true, true, "steam_app_400"]);
                press("B");
                yield ["back to it", () => !m.active];
                is("in front", Pc.of("front").pop(), [name]);
                press("H");
                yield ["what is open", () => m.active && m.top.open && m.over === "switch"];
                is("it is the first, and nothing of the desktop is there", m.top.cards.map(c => c.below === "Waiting for an answer").concat(m.top.cards.length), [true, false, 2]);
                m.choose("home");
                yield ["home", () => at === "home/-" && !m.clear];
                press("H");
                yield* moments();
                const card = m.top.cards.find(c => c.below === "Waiting for an answer");
                m.goTo(card.key);
                yield ["from home too", () => !m.active && m.windowsItem.foremost?.name === name];
                yield ["home is dim behind it", () => m.asking && !m.glass];
                close(name);
                yield* moments();
                inFront("steam_app_400");
                yield ["the game again", () => !m.active && m.clear];
            }
        },
        "holding the center button hides nothing that waits for an answer": function* () {
            yield* picture();
            press("H");
            is("over a new picture", at, "settings/keep");
            pass(20);
            m.asks.type({ title: "Password", secret: true }, () => { });
            m.top.add("half a");
            press("H");
            is("over a password", at, "settings/typing");
            press("B");
            open("kate", 41, "app-org.kde.kate@1.service", true);
            yield ["the other program", () => m.others.length === 1];
            m.leave("restart");
            m.close();
            yield* question();
            press("H");
            is("over the question that holds up a restart", at, "settings/sure");
        },
        "anything at all, while windows come and go (1)": () => anything(seed),
        "anything at all, while windows come and go (2)": () => anything(seed + 1),
        "anything at all, while windows come and go (3)": () => anything(seed + 2),
        "anything at all, with a controller that is ours alone": () => { held(); fills = true; return anything(seed + 3) },
        // --- in the place of the desktop
        "the desktop is back before console mode closes": function* () {
            is("ended once ours was there", [asked("alone").length, Pc.plasma], [1, false]);
            Pc.answers = Object.assign({}, Pc.answers, { desktop: () => null });              // it takes its time
            m.asks.desktop();
            yield* answer("go");
            yield* moments();
            is("meanwhile", [at, m.top.text, quits], ["home/leaving", "Opening your desktop…", 0]);
            press("BCSXAH");
            pass(60);
            is("and nothing leads away from it", [at, asked("desktop").length, quits], ["home/leaving", 1, 0]);
            m.desk();
            is("asked once", asked("desktop").length, 1);
            m.going = "";
            Pc.answers = Object.assign({}, Pc.answers, { desktop: () => { Pc.plasma = true; return { desktop: true } } });
            open("steam", 50, "app-steam@1.service", true);
            yield* moments();
            m.desk();
            is("with Steam open, Big Picture ends too", asked("desktop").map(a => a.steam), [false, true]);
            ends = 1;
            yield ["the end of console mode", () => quits === 1];
            is("as its own wish", Pc.of("ends"), [[0]]);
        },
        "when the desktop doesn't open, console mode stays and says so": function* () {
            Pc.answers = Object.assign({}, Pc.answers, { desktop: { desktop: false } });
            m.asks.desktop();
            yield* answer("go");
            yield ["what it says", () => at === "home/sure" && m.top.title === "The desktop didn’t open"];
            is("on the answer that is safe", m.top.index, 0);
            is("the notices of Flatpaks were given back for the desktop, and taken again", Pc.did.filter(d => /Name$/.test(d[0])).map(d => d[0]), ["ReleaseName", "RequestName"]);
            press("A");
            is("then", [at, quits], ["home/-", 0]);
            m.leave("off");
            is("and the PC can be turned off", [at, Pc.of("off")], ["home/leaving", [["at once"]]]);
            m.over = m.going = "";
            m.asks.desktop();
            yield* answer("go");
            yield ["what it says", () => m.top.title === "The desktop didn’t open"];
            Pc.answers = Object.assign({}, Pc.answers, { desktop: { desktop: true } });
            yield* answer("go");
            ends = 1;
            yield ["the second try", () => quits === 1];
        },
        "Alt+F4 leads to the desktop, and never to nothing": function* () {
            m.close();
            yield ["the question", () => at === "home/sure"];
            is("still there", [m.visible, m.top.title], [true, "Go to the desktop?"]);
            m.close();
            yield* moments();
            press("A");
            is("after a no", [at, m.visible, quits], ["home/-", true, 0]);
        },
        "somebody signs out elsewhere, and a program holds it up": function* () {
            open("kate", 41, "app-org.kde.kate@1.service", true);
            yield ["the other program", () => m.others.length === 1];
            Pc.ending = true;
            m.close();
            yield* moments();
            is("until it has closed", [m.visible, quits], [true, 0]);
            Pc.notices.append({ notificationId: 7, urgency: 4, summary: "", body: "The following applications did not close:\nkate", desktopEntry: "", hints: { "x-kde-eventId": "cancellogout" }, actionNames: { 0: "stop", 1: "go on", length: 2 } });
            yield ["KWin's question", () => !!m.top.request?.held];
            is("the way on", m.top.answers.map(a => a.text), ["Go back", "Close anyway"]);
            press("A");
            Pc.notices.remove(0);
            yield* moments();
            is("called off", [Pc.of("notice"), quits], [[[7, "stop"]], 0]);
            m.close();
            yield* moments();
            close("kate");
            ends = 1;
            yield ["the end of console mode", () => quits === 1];
            is("and nobody needs a desktop then", [Pc.of("ends"), asked("desktop").length], [[[3]], 0]);
        },
        "a desktop that is still copying something stays, and is asked again": function* () {
            m.shell = false;
            Pc.plasma = true;
            Pc.answers = Object.assign({}, Pc.answers, { alone: { alone: false, busy: true } });
            m.replace();
            yield ["what it says", () => toast() === "Your desktop is still copying files."];
            pass(16);
            yield* moments();
            pass(6);
            yield* moments();
            is("asked again", asked("alone").length > 2 && !m.shell, true);
            m.asks.desktop();
            yield* answer("go");
            ends = 1;
            yield ["the way back needs nothing", () => quits === 1];
            is("asked for", asked("desktop"), []);
        },
        "a program that opens while the desktop is still ending stays in front, with the whole screen": function* () {
            m.shell = false;
            Pc.plasma = true;
            Pc.answers = Object.assign({}, Pc.answers, { alone: () => null });
            m.replace();
            pass(4);
            yield* moments();
            open("kate", 41, "app-org.kde.kate@1.service", true);
            Pc.windows.setProperty(Pc.windows.at("kate"), "IsMaximizable", true);
            inFront("kate");
            yield ["in front", () => !m.active && m.windowsItem.foremost?.name === "kate"];
            yield ["the whole screen", () => Pc.of("full").length === 1];
            Pc.plasma = false;
            m.replaced({ alone: true });
            yield* moments();
            is("afterwards", [m.shell, m.active, Pc.of("full").length], [true, false, 1]);
            m.shell = false;
            Pc.plasma = true;
            Pc.answers = Object.assign({}, Pc.answers, { alone: { alone: false, busy: true } });
            const n = asked("alone").length;
            m.replace();
            yield* moments();
            inFront("kate");
            yield ["in front again", () => !m.active];
            for (let i = 0; i < 2; i++) { yield* moments(); pass(6) }
            yield ["asked again, because it still copies something", () => asked("alone").length > n + 2];
            is("and nothing is taken from the front", m.active, false);
        },
        "on the way to a desktop that is still ending, nobody asks for its end again": function* () {
            m.shell = false;
            Pc.plasma = true;
            Pc.answers = Object.assign({}, Pc.answers, { alone: () => null, desktop: () => null });
            m.replace();
            pass(4);
            yield* moments();
            m.asks.desktop();
            yield* answer("go");
            yield ["on the way", () => at === "home/leaving" && asked("desktop").length === 1];
            const n = asked("alone").length;
            m.replaced({ error: "Job for plasma-plasmashell.service canceled." });
            pass(6);
            yield* moments();
            is("not asked again", asked("alone").length, n);
            m.going = m.over = "";
            Pc.answers = Object.assign({}, Pc.answers, { alone: { alone: true }, desktop: { desktop: false } });
            m.slow = true;
            m.desk();
            yield ["the desktop didn't come", () => m.top.title === "The desktop didn’t open"];
            yield ["and then console mode is alone", () => m.shell];
        },
        "no answer about the desktop's end is asked for again": function* () {
            m.shell = false;
            Pc.answers = Object.assign({}, Pc.answers, { alone: { error: "no reply" } });
            m.replace();
            yield ["asked", () => asked("alone").length > 1];
            Pc.answers = Object.assign({}, Pc.answers, { alone: { alone: true } });
            pass(6);
            yield* moments();
            yield ["then it is", () => m.shell];
        },
        "without the desktop, every program's notices come here": function* () {
            is("taken", Pc.serves, true);
            for (const [id, name, title] of [[21, "Discord", "Ana"], [22, "", "Backup is done"]]) { Pc.notices.append({ notificationId: id, urgency: 2, summary: title, body: "Are <b>you</b> there?", applicationName: name, desktopEntry: "", hints: {}, actionNames: { length: 0 } }) }
            yield* moments();
            is("in a line at the top", [toast(), at], ["Backup is done", "home/-"]);
            press("C");
            is("in the menu", [m.top.rows.includes("notes"), m.top.notes], [true, 2]);
            for (let i = 0; i < 9 && m.top.row !== "notes"; i++) { press("d") }
            press("A");
            is("the list", m.top.list?.map(n => [n.title, n.text]), [["Backup is done", "Are you there?"], ["Ana", "Are you there?"]]);
            Pc.notices.remove(0);
            yield* moments();
            is("one that was taken back", [at, m.top.one.title], ["home/notes", "Backup is done"]);
            press("X");
            yield* moments();
            is("and the last one", at, "home/menu");
            is("nothing is left", m.top.rows.includes("notes"), false);
        },
        "the volume shows when somebody turns it elsewhere": function* () {
            const s = PulseAudio.PreferredDevice.sink, was = s.volume;
            s.volume = Math.round(65536 * 0.35);
            is("told", toast(), "35%");
            s.muted = true;
            is("off", toast(), "Sound off");
            s.muted = false;
            press("C");
            for (let i = 0; i < 9 && m.top.row !== "volume"; i++) { press("d") }
            press("r");
            press("B");
            is("not what was turned here", toast(), "35%");
            s.volume = was;
        },
        "over a game the volume and the controller are told in a small window that goes again": function* () {
            const s = PulseAudio.PreferredDevice.sink, was = s.volume, pad = (what, value) => Pc.tell("org.tgos.Pad1", what, value);
            yield ["the small window", () => !!m.aboveItem];
            pad("Here", false); pad("Here", true);
            is("nothing at the start", [toast(), above()], ["", ""]);
            yield* portal();
            Pc.longest = 200;            // with KDE's animations
            const before = Pc.of("front").length, now = () => [at, m.active, m.visiting, toast(), Pc.of("front").length - before];
            s.volume = Math.round(65536 * 0.35);
            is("the volume", [above(), ...now()], ["35%", "starting/-", false, false, "", 0]);
            m.aboveItem.leave();
            is("called off before anything was drawn", above(), "");
            s.volume = Math.round(65536 * 0.4);
            yield ["the word", () => m.aboveItem.message.opacity === 1];
            pass(4); is("for four seconds", above(), "40%"); pass(5);
            const faded = Date.now();
            yield ["the end of it", () => !m.aboveItem.there];
            is("gone as soon as it has faded", Date.now() - faded < 3000, true);
            pad("Battery", 12); is("the battery", above(), "Your controller’s battery is low.");
            pad("Here", true); is("a controller that was there", above(), "Your controller’s battery is low.");
            pad("Here", false); is("without a controller", above(), "Your controller is disconnected.");
            pad("Here", false); pad("Here", true); is("it is back", [above(), ...now()], ["Your controller is connected.", "starting/-", false, false, "", 0]);
            press("C");
            yield ["the menu, and nothing beside it", () => at === "starting/menu" && m.active && !m.aboveItem.there];
            press("B");
            yield ["the game", () => !m.active];
            yield* moments();
            close("steam_app_400");
            yield* over("home/-");
            pad("Here", false); is("on our own screens", [toast(), above()], ["Your controller is disconnected.", ""]);
            s.volume = was;
        },
        "the performance overlay is there over a game and nowhere else, and changes once a second": function* () {
            const counts = () => Pc.of("Count").map(c => c[0]), came = (...what) => Pc.tell("org.tgos.Pictures1", "Came", ...what), its = what => within(m, what, []);
            Pc.sensors = { "gpu/gpu0/totalVram": 2 ** 29, "gpu/gpu0/usage": 3, "gpu/gpu1/totalVram": 16 * 2 ** 30, "gpu/gpu1/usage": 97.4, "gpu/gpu1/temperature": 64.2, "gpu/gpu1/usedVram": 9.8 * 2 ** 30, "cpu/all/usage": 41, "memory/physical/used": 11.2 * 2 ** 30, "memory/physical/total": 31.2 * 2 ** 30 };
            Pc.sounds = ["TV", "Headphones"].map(what => sound.createObject(all, { name: what, description: what }));
            yield ["the overlay", () => !!m.meterItem];
            const o = m.meterItem;
            yield* portal();
            is("off at first, and counted all the same", [o.show, o.there, counts()], ["off", false, [true]]);
            press("C");
            yield ["the menu", () => at === "starting/menu"];
            for (let i = 0; i < 9 && m.top.row !== "meter"; i++) { press("d") }
            is("its line", m.top.row, "meter");
            const line = icon => within(m.top, t => t.icon === icon && t.level !== undefined, [])[0], y = (t, more) => t.mapToItem(m.top, 0, more).y;
            yield* rest(100);            // each line has its place by then
            is("room for all lines above Power", y(line("monitor"), line("monitor").height) <= y(line("power"), 0), true);
            press("l"); is("nothing before Off", o.show, "off");
            press("A"); press("A"); is("around", o.show, "all"); press("A"); is("nothing kept yet", asked("overlay"), [{}]);
            pass(0.5); is("the last of them kept", [o.show, asked("overlay")], ["off", [{}, { show: "off" }]]);
            press("r"); press("r"); press("r"); is("no further", [o.show, o.word], ["all", "Everything"]);
            is("not over our own window", [m.active, o.there, counts()], [true, false, [true, false]]);
            press("B");
            yield ["the game", () => !m.active && o.there];
            is("counting", [counts(), o.now], [[true, false, true], null]);
            came(118, 14);
            is("a second", [o.now.rate, o.now.longest, o.now.lines.map(l => l.text + ": " + l.value)], [118, 14, ["Graphics card: 97%  64°", "Video memory: 9.8 of 16 GB", "Processor: 41%", "Memory: 11.2 of 31 GB"]]);
            o.place.close();
            yield ["the TV is off", () => !o.there];
            pass(2.1);
            yield ["and there again", () => o.there];
            const was = o.now;
            Pc.sensors = Object.assign({}, Pc.sensors, { "cpu/all/usage": 80 });
            is("no change between two seconds", o.now === was, true);
            for (let i = 1; i <= 40; i++) { came(60, i) }
            is("half a minute", [o.past.length, o.past[0].longest, o.past[29].longest], [30, 11, 40]);
            yield* rest(700);            // it has come in by then
            let pictures = 0;
            const drew = () => pictures++;
            o.place.frameSwapped.connect(drew);
            for (let i = 1; i <= 4; i++) { came(60 + i, 14 + i); for (let j = 0; j < 5; j++) { Pc.sensors = Object.assign({}, Pc.sensors, { "cpu/all/usage": 10 * i + j, "gpu/gpu1/temperature": 60 + i + j }); yield* rest(50) } }
            o.place.frameSwapped.disconnect(drew);
            is("one picture for each second and no more, " + pictures, pictures >= 2 && pictures <= 5, true);          // for each of them KWin may have to put the screen together once more
            pass(4.5); is("KWin has started anew", [o.now, counts().slice(-2)], [null, [true, true]]);
            came(90, 12);
            press("C");
            yield ["the menu again", () => m.active];
            is("not counted any longer", counts().slice(-1), [false]);
            came(50, 50); is("one that was on its way", o.now.rate, 90);
            press("B");
            yield ["the game again", () => !m.active && counts().slice(-1)[0]];
            o.turn(-1); is("the frame rate alone reads no sensor", [o.show, its(t => t.sensorId !== undefined).length], ["rate", 0]);
            came(77, 13); is("and shows it", [o.now.rate, o.now.lines], [77, []]);
            open("kate", 41, "app-kate@1.service");
            yield ["not over another program", () => !counts().slice(-1)[0]];
            close("kate"); close("steam_app_400");
            yield* over("home/-");
            is("nor without a game", counts().slice(-1), [false]);
        },
        "beside the menu over a game stands how it ran before, and nothing over the game itself": function* () {
            const came = (...what) => Pc.tell("org.tgos.Pictures1", "Came", ...what), says = () => parts(m.meterItem.place.contentItem, p => p.weight !== undefined && p.visible && p.text, []).map(p => p.text);
            held();
            yield ["the overlay", () => !!m.meterItem];
            const o = m.meterItem;
            yield* portal();
            came(60, 20);
            press("C");
            yield ["the menu over the game", () => m.floats && at === "starting/menu"];
            is("one second is too little", [o.sums, o.there], [false, false]);
            press("B");
            yield ["the game", () => !m.floats];
            for (const [rate, longest] of [[62, 18], [58, 41], [64, 17]]) { came(rate, longest) }
            is("nothing over the game", [o.show, o.there], ["off", false]);
            press("C");
            yield ["with the menu", () => m.floats && o.there];
            is("the seconds before", says(), ["Last 4 seconds", "61", "fps", "slowest 41 ms"]);
            came(20, 200);
            is("and none of those under the menu", says(), ["Last 4 seconds", "61", "fps", "slowest 41 ms"]);
            m.choose("settings");
            yield ["not beside anything else", () => m.over !== "menu" && !o.there];
            press("BB");
            yield ["the game again", () => !m.floats && !m.over && !o.there];
            came(90, 12);
            is("a fifth second", o.past.length, 5);
            close("steam_app_400");
            yield* over("home/-");
            press("C");
            yield ["the menu at home", () => at === "home/menu"];
            is("nothing beside it", o.there, false);
        },
        "the performance overlay stays as it was chosen, and lies beside the menu": function* () {
            Pc.answers = Object.assign({}, Pc.answers, { overlay: v => ({ show: v.show ?? "rate" }) });
            held();
            m.shell = false;
            yield ["none with the desktop there", () => !m.meterItem];
            m.shell = true;
            yield ["the overlay", () => m.meterItem?.show === "rate"];
            yield* portal();
            yield ["over the game", () => m.meterItem.there];
            press("C");
            yield ["the menu over the game", () => m.floats && at === "starting/menu"];
            is("and still there", [m.meterItem.there, m.meterItem.counts, m.active], [true, true, false]);
            m.choose("settings");
            yield ["not beside anything else", () => m.over !== "menu" && !m.meterItem.there];
            press("B");
            yield ["the menu again", () => m.over === "menu" || !m.floats];
            press("B");
            yield* moments();
            is("the game", [m.floats, m.meterItem.counts], [false, true]);
        },
        "with the desktop there the small messages leave the volume to it": function* () {
            m.shell = false;
            yield ["no window for them", () => !m.aboveItem];
            open("kate", 41, "app-kate@1.service");
            yield ["the program", () => !m.active];
            const s = PulseAudio.PreferredDevice.sink, was = s.volume;
            s.volume = Math.round(65536 * 0.35);
            is("told", toast(), "");
            s.volume = was;
        },
        "a program without a window is among what is open": function* () {
            const items = [{ id: ":1.5/Item", name: "Voice chat", icon: "", pid: 77, unit: "app-voice@1.service" }, { id: ":1.6/Item", name: "Kate", icon: "", pid: 41, unit: "" }];
            Pc.answers = Object.assign({}, Pc.answers, { tray: { tray: items }, wake: {} });
            open("kate", 41, "app-org.kde.kate@1.service", true);
            yield* moments();
            press("H");
            yield ["its card", () => m.top.cards.length === 2];
            is("what is open", m.top.cards.map(c => c.name), ["kate", "Voice chat"]);
            for (let i = 0; i < 5 && !m.top.key.startsWith("tray:"); i++) { press("r") }
            press("X");
            is("it has no window to close", [at, m.top.window], ["home/switch", false]);
            press("A");
            is("asked for", [asked("wake"), at, toast()], [[{ id: ":1.5/Item" }], "home/-", "Opening Voice chat…"]);
            open("voice", 77, "app-voice@1.service", true);
            yield ["its window in front", () => Pc.windows.get(Pc.windows.at("voice")).IsActive];
            close("voice");
            yield* moments();
            m.requestActivate();
            yield ["back", () => m.active];
            press("H");
            yield ["its card", () => m.top.cards.length === 2];
            for (let i = 0; i < 5 && !m.top.key.startsWith("tray:"); i++) { press("r") }
            press("A");
            pass(11);
            is("nothing came", [at, toast()], ["home/-", "Voice chat didn’t open."]);
        },
        "without KDE's list of windows holding the center button brings the menu": function* () {
            Pc.windows.remove(Pc.windows.at(mine));
            yield* moments();
            press("H");
            is("in its place", at, "home/menu");
            is("the line that leads there", m.top.rows.includes("switch"), false);
        },
        "the menu leads to what is open, and back": function* () {
            open("kate", 41, "app-org.kde.kate@1.service", true);
            yield* moments();
            press("S");
            for (let i = 0; i < 9 && m.top.row !== "switch"; i++) { press("d") }
            is("how many", [m.top.row, m.top.others], ["switch", 1]);
            press("A");
            is("what is open", at, "home/switch");
            press("B");
            is("back in the menu", at, "home/menu");
            press("B");
            is("and home", at, "home/-");
            press("HH");
            is("held twice", at, "home/-");
            press("HC");
            is("held and pressed", at, "home/-");
        },
        "the answers of every question stand in the middle, all equally wide": function* () {
            const long = "The Extremely Long Name of a Game That Goes On and On and Never Ends", seen = [];
            const look = () => {
                const keys = parts(m.top, p => p.tall === true).map(on), left = keys[0].x, right = 1920 - keys[keys.length - 1].x - keys[keys.length - 1].width;
                seen.push(keys.length);
                is(m.top.title + ": from the left and from the right", Math.abs(left - right) < 1, true);
                is(m.top.title + ": as wide as each other", new Set(keys.map(k => Math.round(k.width))).size, 1);
                for (const t of parts(m.top, p => typeof p.contentWidth === "number" && p.text)) { is(m.top.title + ": " + t.text + ", off the middle of its box", Math.abs(middle(t) - (key(t) ? on(key(t)).x + on(key(t)).width / 2 : 960)) < 1, true) }
                inside(m.top);
            };
            for (const name of ["", long]) {
                m.running = name ? { id: "steam:1", name: name, store: "Steam" } : null;
                for (const what of ["power", "change", "quit", "keep"]) { if (name || what === "power" || what === "keep") { m.over = what; yield* moments(); look() } }
                m.asks.desktop();
                yield* moments();
                look();
            }
            m.over = "";
            m.running = null;
            Pc.notices.append({ notificationId: 9, urgency: 4, summary: "The disk is full", body: "Make room. ".repeat(40), desktopEntry: "", hints: {}, actionNames: { length: 0 } });
            yield* moments();
            pass(5);
            yield* moments();
            is("the notice", at, "home/notice");
            look();
            is("how many answers", seen, [4, 2, 2, 4, 2, 1, 2, 2, 1]);
        },
        "no name leaves its box, however long it is and however many there are": function* () {
            const names = ["W".repeat(32), "The Johnson Family Upstairs WiFi", "Home", "A Really Really Long Name Indeed "];
            Pc.devices = Array.from({ length: 24 }, (_, i) => ({ address: "11:22:33:44:55:" + (10 + i), name: names[i % 4].repeat(3) + i, friendlyName: names[i % 4].repeat(3) + i, paired: true, connected: i < 2, icon: "input-gaming", battery: { percentage: 100 } }));
            Pc.sounds = Array.from({ length: 14 }, (_, i) => sound.createObject(all, { name: "out" + i, description: names[i % 4].repeat(3) + i }));
            m.take({ games: Array.from({ length: 30 }, (_, i) => Object.assign({}, games[0], { id: "steam:" + i, name: names[i % 4].repeat(3) + i, store: "Epic Games", last: 1, minutes: 99999, size: 9e11 })), left_out: [] });
            m.running = { id: "steam:0", name: names[0].repeat(3), store: "Steam" };
            for (const page of ["home", "library", "game", "starting"]) {
                m.page = page;
                if (page === "game") { m.top.game = m.running }
                if (page === "starting") { m.top.begin(m.running) }
                yield* moments();
                inside(m.top, true);
            }
            m.over = "menu";
            yield* moments();
            inside(m.top);
            m.asks.say(names[0].repeat(4), "wifi");
            m.asks.type({ title: names[0].repeat(4), secret: false }, () => { });
            yield* moments();
            inside(m.top.parent, true);
            m.asks.choose(names[0].repeat(8), Array.from({ length: 24 }, (_, i) => ({ text: names[i % 4].repeat(3) + i, marked: i === 12, what: () => { } })));
            yield* moments();
            for (let i = 0; i < 26; i++) { inside(m.top); press(i < 13 ? "u" : "d") }
            m.over = "";
            m.running = null;
            m.page = "settings";
            yield ["the networks", () => !!Pc.networks];
            for (let i = 0; i < 25; i++) { Pc.networks.append({ Type: 14, DeviceName: "wlan0", DevicePath: "/dev/1", SpecificPath: "/ap/" + i, ItemUniqueName: names[i % 4] + i, Ssid: names[i % 4] + i, Uuid: "", ConnectionPath: "", ConnectionState: i ? 4 : 2, SecurityType: i % 2 ? 7 : 1, Signal: 99 - i }) }
            for (const [page, least] of [["Wi-Fi", 26], ["Bluetooth", 26], ["Sound", 16]]) {
                yield* moments();
                press("r");
                yield ["the lines of " + page, () => m.top.inside];
                const list = parts(m.top, p => p.rows && p.card)[0];
                is(page + ": lines", list.rows.length >= least, true);
                for (let i = 0; i < list.rows.length + 2; i++) {
                    inside(m.top);
                    const place = on(list), line = on(parts(list, p => p !== list && p.here === true)[0]);
                    is(page + ": the chosen line can be seen", line.y >= place.y && line.y + line.height <= place.y + list.room, true);
                    is(page + ": the card ends on the screen", place.y + list.room <= 1080, true);
                    press("d");
                }
                press("Bd");
            }
        },
        "a long list stays on its line while others come and go": function* () {
            const network = i => ({ Type: 14, DeviceName: "wlan0", DevicePath: "/dev/1", SpecificPath: "/ap/" + i, ItemUniqueName: "Net " + i, Ssid: "Net " + i, Uuid: "", ConnectionPath: "", ConnectionState: 4, SecurityType: 7, Signal: 99 - i });
            m.page = "settings";
            yield ["the networks", () => !!Pc.networks];
            for (let i = 0; i < 20; i++) { Pc.networks.append(network(i)) }
            yield* moments();
            press("r");
            yield ["the lines", () => m.top.inside];
            const list = parts(m.top, p => p.rows && p.card)[0], seen = what => {
                const place = on(list), line = parts(list, p => p !== list && p.here === true).map(on)[0];
                is(what, !!line && line.y >= place.y && line.y + line.height <= place.y + list.room, true);
            };
            for (let i = 0; i < 15; i++) { press("d") }
            const was = list.at;
            seen("before");
            Pc.networks.append(network(20));
            yield* moments();
            seen("one more below");
            Pc.networks.remove(19, 2);
            yield* moments();
            seen("two less below");
            Pc.networks.remove(1);
            yield* moments();
            seen("one less above");
            is("the line", list.at, was);
        },
        "the PC asks for the password unless somebody has said that it is fine without": function* () {
            const pc = { start: { on: false }, button: { on: true }, password: { on: true, fixed: false } };
            Pc.answers = Object.assign({}, Pc.answers, Object.assign({}, ...Object.keys(pc).map(what => ({ [what]: v => { if (v.on !== undefined) { pc[what].on = v.on } return Object.assign({}, pc[what]) } }))));
            const list = () => parts(m.top, p => p.rows && p.card)[0], line = () => list().rows.find(r => r.key === "password");
            yield* pick("settings");
            press("dddddd");
            yield ["the lines", () => m.top.ready && list().rows.length === 5];
            is("it does", [line().text, line().toggled], ["Ask for your password after sleep and breaks", 1]);
            press("rddA");
            is("what it asks", [at, m.top.title, m.top.text, m.top.answers.map(a => a.text), m.top.index], ["settings/sure", "Open without a password?", "Anyone who wakes this PC gets into your account, on the desktop too.", ["Keep asking", "Don’t ask"], 0]);
            press("A");
            yield* moments();
            is("the answer that changes nothing", [at, pc.password.on, asked("password").filter(v => v.on !== undefined)], ["settings/-", true, []]);
            press("A");
            yield* answer("go");
            yield ["it doesn't ask anymore", () => !pc.password.on && line().toggled === 0];
            press("BBB");
            m.over = "power";
            yield* moments();
            is("and the question before sleep knows", m.top.text, "");
            press("BB");
            yield* pick("settings");
            press("dddddd");
            yield ["the lines again", () => m.top.ready && list().rows.length === 5];
            press("r");
            for (let i = 0; i < 4 && list().at !== "password"; i++) { press("d") }
            press("A");
            yield ["on again, without a question", () => pc.password.on && line().toggled === 1 && !m.over];
            pc.password.fixed = true;                // whoever looks after the PC has locked it
            elsewhere.requestActivate();
            yield ["another window is in front", () => !m.active];
            Pc.windows.front(mine);
            m.requestActivate();
            yield ["it isn't offered", () => list().rows.length === 4 && !line()];
            m.over = "power";
            yield* moments();
            is("it asks after sleep", m.top.text, "After sleep, you’ll need a keyboard to unlock your PC.");
        },
        "after a crash console mode is back: at home it says so once": function* () {
            m.again = "home";
            yield ["the word", () => toast() === "Console mode closed by itself and is back."];
            is("once", [m.again, at], ["", "home/-"]);
        },
        "after a crash the game stays in front, and home says so when somebody comes there": function* () {
            open("steam_app_400", 11, "app-steam-app400-7.scope");
            yield ["the game", () => !m.active && m.covered && m.running?.id === "steam:400"];
            Pc.did = [];
            m.again = "game";
            m.hides = true;
            m.replace();
            pass(1);
            yield* moments();
            is("in front", [m.active, m.hides, Pc.of("front"), toast()], [false, false, [["steam_app_400"]], ""]);
            press("C");
            yield ["its menu", () => m.active && m.over === "menu"];
            is("over the game", [m.glass, toast()], [true, ""]);
            m.choose("home");
            yield ["the word", () => toast() === "Console mode closed by itself and is back."];
        },
        "the service knows whether a program is in front, for a crash": function* () {
            yield* portal();
            pass(1);
            is("the game is", asked("stands").pop(), { in: "game" });
            press("C");
            yield ["the menu", () => m.over === "menu" && m.active];
            pass(1);
            is("also under the menu", asked("stands").length, 1);
            m.choose("home");
            yield ["home", () => at === "home/-" && !m.clear];
            pass(1);
            is("then home is", asked("stands").pop(), { in: "home" });
        },
        "on the way from a game to the desktop the service isn't told that console mode is in front": function* () {
            yield* portal();
            pass(1);
            Pc.answers = Object.assign({}, Pc.answers, { desktop: () => null });
            press("C");
            yield ["the menu", () => m.over === "menu" && m.active];
            m.choose("desktop");
            yield* answer("go");
            yield* moments();
            pass(2);
            yield* moments();
            is("only the game", [at, ...asked("stands").map(a => a.in)], ["home/leaving", "game"]);
        },
        "both ways into console mode have their switch, and show what Settings on the desktop has made of them": function* () {
            const pc = { start: false, button: true }, ways = what => v => { if (v.on !== undefined) { pc[what] = v.on } return { on: pc[what] } };
            Pc.answers = Object.assign({}, Pc.answers, { start: ways("start"), button: ways("button"), password: { on: true, fixed: true } });
            const list = () => parts(m.top, p => p.rows && p.card)[0], shown = () => list().rows.filter(r => r.toggled !== undefined).map(r => [r.key, r.toggled]);
            yield* pick("settings");
            press("dddddd");
            yield ["the lines", () => m.top.ready && list().rows.length === 4];
            is("the lines", shown(), [["start", 0], ["button", 1]]);
            const line = list().rows[1];
            is("the words", [line.text, line.about], ["Hold the center button to open it", "3 seconds, on the desktop"]);
            press("rdA");
            yield ["the second one is off", () => !pc.button && shown()[1][1] === 0];
            is("only that one", [shown(), pc], [[["start", 0], ["button", 0]], { start: false, button: false }]);
            press("uA");
            yield ["the first one is on", () => pc.start && shown()[0][1] === 1];
            is("and only that one", shown(), [["start", 1], ["button", 0]]);
            pc.button = true;                // somebody has pressed the switch in Settings meanwhile
            elsewhere.requestActivate();
            yield ["another window is in front", () => !m.active];
            Pc.windows.front(mine);
            m.requestActivate();
            yield ["the switch in Settings shows here too", () => shown()[1][1] === 1];
            Pc.answers = Object.assign({}, Pc.answers, { button: { error: "systemctl: no" } });
            press("dA");
            yield* moments();
            is("one that can't be changed stays", shown(), [["start", 1], ["button", 1]]);
        },
        "a network that goes away while its page closes says nothing": function* () {
            for (const leave of [() => { m.page = "home" }, () => press("d")]) {
                Pc.networks = null;
                m.page = "settings";
                yield ["the networks", () => !!Pc.networks];
                for (let i = 0; i < 3; i++) { Pc.networks.append({ Type: 14, DeviceName: "wlan0", DevicePath: "/dev/1", SpecificPath: "/ap/" + i, ItemUniqueName: "Net " + i, Ssid: "Net " + i, Uuid: "", ConnectionPath: "", ConnectionState: 4, SecurityType: 7, Signal: 80 }) }
                yield* moments();
                Pc.networks.remove(0);
                leave();
                yield* moments();
            }
        },
        "letters and pictures have every dot of a 4K screen": function* () {
            const cover = m.top.apps[0].image;
            m.visibility = Window.Windowed; m.width = 3840; m.height = 2160;
            m.take({ games: [{ id: "steam:400", name: "Portal", store: "Steam", last: 9, minutes: 0, size: 0, tall: cover, wide: "", hero: cover, logo: "" }], left_out: [] });
            yield ["a screen with twice the dots", () => within(m, i => i.scale === 2, []).length > 0];
            const words = within(m, i => typeof i.renderType === "number" && typeof i.lineHeight === "number", []), stored = within(m, i => i.layer?.enabled && !i.layer.effect, []);
            is("letters that are an enlarged picture", words.filter(w => w.renderType !== Text.NativeRendering).map(w => w.text), []);
            const long = words.find(w => w.text === "No games yet");
            is("how large letters are drawn, and shown", [long.font.pixelSize, Math.round(on(long).height / long.height * 1000)], [88, 500]);
            is("something to look at", [words.length > 20, stored.length > 2], [true, true]);
            is("pictures drawn smaller than they are shown", stored.filter(i => i.gradient === undefined && !/^BlurItem/.test(i.toString()) && i.layer.textureSize.width < i.width * 2 - 1).map(i => [i.toString().split("(")[0], i.width, i.layer.textureSize.width]), []);
        },
        "a word is never stretched on a button that grows and gives way": function* () {
            const down = on => Pc.tell("org.tgos.Pad1", "Press", on), seen = [];
            for (const [name, there] of [["a game", () => press("H")], ["the menu", () => { m.over = ""; press("C") }], ["a line of the settings", () => { m.over = ""; m.page = "settings"; press("d") }],
                    ["the keyboard", () => { m.page = "home"; m.asks.type({ title: "Name", secret: false, least: 0, most: 9 }, () => { }) }]]) {
                there();
                yield* moments();
                if (name === "the menu") { press("r") }
                yield* moments();
                const grown = within(m.contentItem, p => p.sheet !== undefined && p.inside !== undefined && p.even !== undefined && p.text && p.visible, []);
                down(true);
                for (let i = 0; i < 20; i++) { stretched(); seen.push(...grown.filter(w => Math.abs(w.inside - 1) > 0.005).map(() => name)); yield }
                m.pressed = null;                 // let go of it without doing it
                if (m.top.held) { m.top.held = false }
                stretched();
            }
            is("what grew or gave way", [...new Set(seen)], ["the menu", "a line of the settings", "the keyboard"]);
        },
        "the menu and the list of what is open lie over a program, not over a page of ours": function* () {
            const pages = m.sheets, ground = m.floors, seen = [], note = () => seen.push(pages.visible || ground.visible);
            for (const [name, unit, key, over] of [["kate", "app-org.kde.kate@1.service", "H", "switch"], ["steam_app_400", "app-steam-app400-7.scope", "H", "switch"], ["steam_app_400", "app-steam-app400-7.scope", "C", "menu"]]) {
                fills = name !== "kate";
                if (Pc.windows.at(name) < 0) { open(name, 40 + name.length, unit) } else { inFront(name) }
                if (!fills) { Pc.windows.setProperty(Pc.windows.at(name), "IsMaximized", true) }
                yield ["nothing of ours behind " + name, () => !m.active && m.empty && !pages.visible && !ground.visible];
                pages.visibleChanged.connect(note); ground.visibleChanged.connect(note);
                press(key);
                yield [over + " over " + name, () => m.active && m.over === over && m.top.open];
                pass(1);
                yield* moments();
                is("a page of ours came between", [seen, pages.visible, ground.visible], [[], false, false]);
                press("B");
                yield [name + " again", () => !m.active];
                yield* moments();
                is("on the way back", [seen, pages.visible, ground.visible], [[], false, false]);
                pages.visibleChanged.disconnect(note); ground.visibleChanged.disconnect(note);
            }
            press("H");
            yield ["what is open", () => m.active && m.top.open];
            Pc.windows.setProperty(Pc.windows.at("steam_app_400"), "IsMinimized", true);
            yield ["the ground, once the game has put itself away", () => ground.visible];
            press("rrrrA");
            const to = m.over;
            if (to === "sure") { press("BlA") }
            yield ["the home screen", () => at === "home/-" && pages.opacity === 1 && ground.opacity === 1];
        },
        "the settings and everything else from the menu lie over the game, and lead back into it": function* () {
            const pages = m.sheets, ground = m.floors, seen = [], note = () => seen.push([at, pages.visible, ground.visible, m.clear, m.glass, m.active].join(" "));
            fills = true;
            open("steam_app_400", 44, "app-steam-app400-7.scope");
            yield ["nothing of ours behind it", () => !m.active && m.empty && !pages.visible && !ground.visible];
            pages.visibleChanged.connect(note); ground.visibleChanged.connect(note);
            for (const [ways, there] of [[["B", "B"], "settings/-"], [["C"], "settings/-"], [["r", "B", "B", "B"], "settings/-"]]) {
                press("C");
                yield ["the menu", () => m.active && at === "home/menu" && m.top.open];
                m.choose("settings");
                yield* moments();
                is("the settings", [at, m.laid, m.top.laid, m.top.opacity], [there, true, true, 1]);
                for (const k of ways) { press(k); yield* moments() }
                yield ["the game, after " + ways.join(" "), () => !m.active];
                yield* moments();
                is("where it is then", [at, Pc.of("front").pop(), m.top.game?.name], ["home/-", ["steam_app_400"], m.running.name]);
            }
            for (const what of ["power", "desktop", "quit"]) {
                press("C");
                yield ["the menu", () => m.active && m.over === "menu"];
                m.choose(what);
                yield* moments();
                is("a question over the game: " + what, [m.over !== "menu" && m.over !== "", m.glass], [true, true]);
                press("B"); press("B");
                yield ["the game after " + what, () => !m.active];
                yield* moments();
            }
            press("C");
            yield ["the menu", () => m.active && m.over === "menu"];
            m.choose("power");
            yield* answer("sleep");
            yield ["the game after sleep", () => !m.active];
            press("C");
            yield ["the menu", () => m.active && m.over === "menu"];
            m.choose("settings");
            yield* moments();
            press("H");
            yield ["what is open, from the settings", () => m.over === "switch" && m.top.open];
            is("the game is first", [m.page, m.visiting, m.top.cards[0].name], ["home", true, m.running.name]);
            press("B");
            yield ["the game", () => !m.active];
            is("a page of ours came between", seen, []);
            pages.visibleChanged.disconnect(note); ground.visibleChanged.disconnect(note);
            press("C");
            yield ["the menu", () => m.active && m.over === "menu"];
            m.choose("settings");
            yield* moments();
            close("steam_app_400");
            pass(12);
            yield ["the settings as a page, once the game has closed", () => at === "settings/-" && !m.laid && ground.visible];
            press("B");
            is("home", at, "home/-");
        },
        "home is there as soon as the game has closed that was quit, and nothing else before it": function* () {
            open("steam_app_400", 44, "app-steam-app400-7.scope");
            yield ["the game", () => !m.active && m.clear];
            press("C");
            yield ["the menu", () => m.active && m.over === "menu"];
            m.choose("quit");
            yield* answer("end");
            is("the game is still there", [at, m.glass], ["home/quit", true]);
            Pc.answers = Object.assign({}, Pc.answers, { alive: { alive: true } });
            m.windowsItem.ending = false;            // it takes a while until all of it is gone
            close("steam_app_400");
            yield ["home behind the question", () => at === "home/quit" && !m.clear && m.floors.visible && m.sheets.visible];
            Pc.answers = Object.assign({}, Pc.answers, { alive: { alive: false } });
            yield* over("home/-");
        },
        "the picture and the name of a game stay where they are when its page opens and when it starts": function* () {
            m.take({ games: games.map(g => Object.assign({}, g, { hero: m.top.apps[0].image })), left_out: [] });
            yield* pick("steam:620", "Y");
            press("B");
            const scene = parts(m.contentItem, p => p.foot !== undefined)[0], called = () => parts(m.contentItem, p => p.toString().startsWith("Name_")), where = () => { const all = called(); return all.length === 1 ? [all[0].opacity, on(all[0]).x, on(all[0]).y, scene.picture.shown.opacity] : ["names", all.length] };
            yield ["its name and its picture", () => scene.said === 1 && scene.picture.shown.opacity === 1 && scene.shown.id === "steam:620"];
            const was = where(), seen = [], halfway = [];
            const watch = function* (to) { for (let i = 0; i < 400 && !to(); i++) { seen.push(where()); halfway.push(m.top.shown ?? m.top.away); yield } for (let i = 0; i < 20; i++) { seen.push(where()); yield } };
            press("Y");
            yield* watch(() => at === "game/-" && m.top.shown === 1);
            press("B");
            yield* watch(() => at === "home/-" && m.top.away === 0);
            press("A");
            yield* watch(() => at === "starting/-" && m.top.shown === 1);
            is("moved or faded", seen.filter(s => JSON.stringify(s) !== JSON.stringify(was)).slice(0, 3), []);
            is("the pages were seen on their way", halfway.filter(s => s > 0 && s < 1).length > 5, true);
        },
        "a game without a picture has the ground of the home screen, and not the picture of another": function* () {
            m.take({ games: games.map((g, i) => Object.assign({}, g, { hero: i ? "" : m.top.apps[0].image, wide: "" })), left_out: [] });
            const scene = parts(m.contentItem, p => p.foot !== undefined)[0], sheets = () => scene.picture.children.filter(c => c.up !== undefined).map(c => c.opacity);
            yield ["the first one's picture", () => sheets().includes(1)];
            is("one of the two", sheets().sort(), [0, 1]);
            press("r");
            yield ["nothing of it is left", () => sheets().every(o => o === 0)];
            m.take({ games: games.map((g, i) => Object.assign({}, g, { hero: i === 1 ? "file:///nowhere.png" : i ? "" : m.top.apps[0].image, wide: "" })), left_out: [] });
            yield* moments();
            yield ["nor behind one that can't be read", () => sheets().every(o => o === 0)];
            press("l");
            yield ["and it comes back", () => sheets().includes(1)];
        },
        "what the buttons do stands at one place, whatever is open, and nothing lies under it": function* () {
            m.take({ games: Array.from({ length: 40 }, (_, i) => Object.assign({}, games[0], { id: "steam:" + (1000 + i), name: "Game number " + i })).concat(games), left_out: [] });
            yield* moments();
            const strip = parts(m.contentItem, p => p.now !== undefined && p.list !== undefined)[0], line = [...strip.children].find(p => p.spacing > 0);
            const seen = function* (what, buttons) {
                yield [what, () => JSON.stringify(strip.shown.map(h => h.button)) === JSON.stringify(buttons) && line.opacity === 1];
                yield* moments();
                const is_ = on(line), under = parts(m.top, p => typeof p.contentWidth === "number" && p.text).filter(t => { const b = t.mapToItem(m.top.parent, 0, 0, t.contentWidth, t.contentHeight); return b.y + b.height > is_.y && b.y < is_.y + is_.height && b.x + b.width > is_.x });
                is(what + ": where", [Math.round(is_.x + is_.width), Math.round(is_.y + is_.height / 2)], [1824, 998]);
                is(what + ": under it", under.map(t => t.text), []);
                is(what + ": what can be scrolled ends above it", parts(m.top, p => p.clip === true && p.children.length).filter(p => { const b = on(p); return b.width > 300 && b.y + b.height > is_.y }).map(String), []);
            };
            yield* seen("home", ["yes", "more", "start"]);
            press("Y"); yield* seen("the page of a game", ["yes", "no"]);
            press("B"); yield* pick("library"); yield ["the library", () => m.top.game && m.page === "library"]; yield* seen("the library", ["yes", "no"]);
            press("ddd"); yield* seen("further down", ["yes", "no"]);
            press("B"); yield* pick("settings"); yield* seen("the settings", ["yes", "no"]);
            press("C"); yield* seen("the menu", ["yes", "no"]);
            m.choose("power"); yield* seen("a question", ["yes", "no"]);
            press("B"); m.choose("switch"); yield* seen("what is open", ["yes", "no"]);
            press("B"); press("B"); m.asks.type({ title: "Password", secret: true, least: 1, most: 9 }, () => { }); yield* seen("typing", ["no"]);
            press("B"); m.asks.choose("Pick", Array.from({ length: 30 }, (_, i) => ({ text: "Line " + i, what: () => { } }))); yield* seen("a list", ["yes", "no"]);
            press("B"); m.page = "home";
            open("steam_app_400", 44, "app-steam-app400-7.scope");
            yield ["a game is in front", () => !m.active && m.clear];
            is("nothing of it over a game", strip.shown.length, 0);
            press("H"); yield* seen("the menu over the game", ["yes", "no"]);
        },
        "from the page of a running game one press leads into it, and one that didn't start can be started again": function* () {
            open("steam_app_400", 44, "app-steam-app400-7.scope");
            yield ["the game", () => !m.active && !!m.running];
            m.page = "starting";
            m.requestActivate();
            yield ["its page", () => m.active && at === "starting/-" && !m.clear];
            press("A");
            yield ["the game again", () => !m.active];
            close("steam_app_400");
            yield* over("home/-");
            let asked = 0;
            Pc.answers = Object.assign({}, Pc.answers, { play: () => { asked++; return { error: "nothing" } } });
            m.play(parts(m.contentItem, p => p.games && p.told !== undefined)[0].games[0]);
            yield ["it didn't start", () => m.top.failed];
            m.closed = 0;                // the presses right after a game has closed were meant for it
            press("A");
            yield ["it is asked for again", () => asked === 2];
        },
        "without the desktop a program gets the whole screen, and its own size back on the way there": function* () {
            const large = (name, pid, unit, now, can) => { open(name, pid, unit, true); const i = Pc.windows.at(name); Pc.windows.setProperty(i, "IsMaximizable", can); Pc.windows.setProperty(i, "IsMaximized", now); inFront(name) };
            for (const one of [["kate", 41, "app-org.kde.kate@1.service", false, true], ["org.kde.kcalc", 42, "app-org.kde.kcalc@1.service", false, false], ["org.kde.dolphin", 43, "app-org.kde.dolphin@1.service", true, true], ["steam_app_400", 44, "app-steam-app400-7.scope", false, true]]) {
                large(...one);
                yield [one[0], () => !m.active && m.windowsItem.foremost?.name === one[0]];
                yield* moments();
                pass(3);
            }
            is("KWin's own full screen, and not for what has one size only", Pc.of("full"), [["kate"], ["org.kde.dolphin"], ["steam_app_400"]]);
            Pc.windows.setProperty(Pc.windows.at("kate"), "IsFullScreen", false);         // somebody has made it smaller
            inFront("kate");
            yield* moments();
            is("once", Pc.of("full").length, 3);
            Pc.windows.setProperty(Pc.windows.at("kate"), "IsFullScreen", true);
            press("C");
            yield ["the menu", () => m.active && m.over === "menu"];
            m.asks.desktop();
            yield* answer("go");
            ends = 1;
            yield ["the end of console mode", () => { pass(1); return quits === 1 }];
            is("and back", Pc.of("full").slice(3).map(w => w[0]).sort(), ["kate", "org.kde.dolphin", "steam_app_400"]);
            is("nothing is put away that fills the screen only here", Pc.of("minimize"), []);
        },
        "a game that fills the screen by itself, Steam and a question of a launcher are left as they are": function* () {
            const comes = (name, pid, unit) => { open(name, pid, unit, true); Pc.windows.setProperty(Pc.windows.at(name), "IsMaximizable", true); inFront(name) };
            comes("steam_app_400", 44, "app-steam-app400-7.scope");
            yield ["the game", () => !m.active && m.windowsItem.foremost?.name === "steam_app_400"];
            yield* moments();
            Pc.windows.setProperty(Pc.windows.at("steam_app_400"), "IsFullScreen", true);
            pass(3);
            for (const [name, unit] of [["steam", "app-steam@1.service"], ["zenity", "app-heroic@1.service"], ["org.kde.polkit-kde-authentication-agent-1", "plasma-polkit-agent.service"]]) {
                comes(name, 50, unit);
                yield* moments();
                pass(3);
            }
            is("asked of none", Pc.of("full"), []);
        },
        "the ring on the way in gives way to the home screen, and on the way back it is there again": function* () {
            const rings = () => within(m, p => p.opens !== undefined && p.high !== undefined, []), pages = m.sheets.parent;
            is("at first nothing of ours can be seen", [m.stage, m.floors.visible, pages.opacity < 0.01, rings().length], [0, false, true, 1]);
            yield ["the ring over the home screen", () => m.stage === 1];
            is("the ring lies over it", [m.floors.visible, pages.opacity, rings()[0].back, Pc.of("intro")], [true, 1, false, []]);
            yield ["it opens", () => m.stage === 2];
            is("not before it was seen", Date.now() - Look.began >= Look.lit - 10, true);
            is("the first window is gone", [Look.intro, Pc.of("intro")], [null, [["closed"]]]);
            press("r");
            is("from now on a press counts", m.top.index, 1);
            yield ["the end of the ring", () => m.stage === 3];
            yield* moments();
            is("nothing is left of it", [rings().length, m.sheets.scale, pages.opacity], [0, 1, 1]);
            m.asks.desktop();
            yield* answer("go");
            ends = 1;
            const since = Date.now();
            is("the ring on the way back", [rings().length, rings()[0]?.back, rings()[0]?.word], [1, true, "Desktop"]);
            yield ["the end of console mode", () => quits === 1];
            is("not before the ring is out, also when the desktop is there at once", Date.now() - since >= Look.cooled, true);
        },
        "the first window's ring stands still when that window is gone": function* () {
            const part = Qt.createComponent("Intro.qml"), first = part.createObject(all, { pictures: 4 }), ring = first.contentItem.children[0];
            ring.go();
            is("it moves", [part.errorString(), first.visible, ring.moves], ["", true, true]);
            first.close();
            is("and then no longer", [first.visible, ring.moves], [false, false]);
            first.destroy();
        },
        "the ring on the way in opens at once when somebody presses something, and that press starts nothing": function* () {
            for (const k of "ArYXBS") { is("before " + k, [m.stage, Pc.of("intro").length], [0, 0]); press(k); is("after " + k, [m.stage, m.top.index, at, asked("play"), Pc.of("intro").length], [2, 0, "home/-", [], 1]); if (k !== "S") { m.destroy(); Pc.did = []; Pc.windows.clear(); opens(); yield ["the home screen", () => m.active && m.top.ready && m.shell] } }
            press("r");
            is("the next one counts", m.top.index, 1);
            yield ["the end of the ring", () => m.stage === 3];
        },
        "the ring on the way in is no reason to wait for the menu": function* () {
            press("C");
            is("the menu", [at, m.stage], ["home/menu", 2]);
            press("B");
            is("and back", at, "home/-");
        },
        "the ring isn't there without animations": function* () {
            yield ["the home screen", () => m.stage === 3];
            is("at once", [Date.now() - Look.began < 1000, Look.intro, Pc.of("intro"), m.sheets.scale], [true, null, [["closed"]], 1]);
            m.asks.desktop();
            yield* answer("go");
            ends = 1;
            is("and not on the way back", [m.homeward, within(m, p => p.opens !== undefined && p.high !== undefined, []).length], [false, 0]);
            yield ["the end of console mode", () => { pass(1); return quits === 1 }];
        },
        "the arrow of the mouse comes only when somebody really moves the mouse, and lies over everything": function* () {
            held();
            const its = place => parts(place, p => typeof p.hide === "function" && p.rest !== undefined)[0], arrow = its(m.contentItem), to = (x, y) => tester.mouseMove(m.contentItem, x, y, -1, 0, 0);
            to(100, 100); is("it comes in", arrow.shown, false);
            for (let i = 0; i < 9; i++) { to(400, 200) }
            is("a leap, told again and again, as when the TV gets another size", arrow.shown, false);
            pass(0.5);
            for (let i = 0; i < 20; i++) { to(400 + i % 3, 200); if (i % 2) { pass(0.5) } }
            is("a table that shakes", arrow.shown, false);
            for (let i = 1; i <= 3; i++) { to(400 + 10 * i, 200) }
            is("the mouse is moved", arrow.shown, true);
            pass(3.1); is("and rests", arrow.shown, false);
            is("nothing lies over it", m.contentItem.children.every(c => c === arrow || c.z < arrow.z), true);
            yield* portal();
            press("C");
            yield ["the menu over the game", () => m.over === "menu" && m.floats];
            const lid = m.top.parent.parent, other = its(lid);
            is("not over the game either", lid !== m.contentItem && Array.from(lid.children).every(c => c === other || c.z < other.z), true);
            is("where the menu comes, there is none", other.shown, false);
        },
        "the mouse lights what it points at, never two at a time, and a press does it": function* () {
            const home = m.top, shelf = tiles().find(t => t.name === "Library");
            yield* aim(tiles()[2]); is("the third tile", [home.index, lit(m.sheets).length], [2, 1]);
            yield* aim(tiles()[0]); is("the first one", [home.index, lit(m.sheets).length], [0, 1]);
            tester.mouseWheel(m.contentItem, 100, 100, 0, 0, 0, -120, -1); is("the wheel", home.index, 1);
            press("r"); is("the controller goes on from there", home.index, 2);
            yield* rest(400);
            is("and nothing that comes to lie under the arrow takes it back", home.index, 2);
            press("C"); yield* moments();
            yield* rest(500);
            const blocks = keys(m.top);
            yield* aim(blocks[1]); is("in the menu", [m.top.row, m.top.column, lit(m.top).length], ["top", 1, 1]);
            yield* aim(blocks.find(k => k.text === "Settings")); is("a line of it", [m.top.row, lit(m.top).length], ["settings", 1]);
            const level = blocks.find(k => k.level >= 0);
            if (level) { tester.mousePress(level, 84 + (level.width - 200) * 0.25, level.height / 2, Qt.LeftButton, 0, -1); is("the slider", Math.round(m.top.sound.level * 100), 25); tester.mouseRelease(level, 200, 20, Qt.LeftButton, 0, -1); is("stays there", [at, m.top.row], ["home/menu", "volume"]) }
            yield* aim(shelf);
            is("the tiles behind it don't hear of the mouse", home.index, 2);
            tester.mouseClick(m.contentItem, 100, 100, Qt.RightButton, 0, -1); is("the right button goes back", at, "home/-");
            yield* rest(500);
            yield* aim(shelf); tester.mousePress(shelf, 40, 40, Qt.LeftButton, 0, -1); is("it goes down", shelf.pressed, true);
            tester.mouseRelease(shelf, 40, 40, Qt.LeftButton, 0, -1); yield* over("library/-");
        },
        "covers, stores and sections don't change on the way of the mouse to something else": function* () {
            m.page = "library"; yield* rest(600);
            const library = m.top, covers = parts(library, p => p.below !== undefined && p.wordSize === undefined && p.image !== undefined), tabs = parts(library, p => p.on !== undefined && p.modelData !== undefined);
            yield* aim(covers[1]); is("a cover", [library.index, lit(library).length], [1, 1]);
            yield* aim(tabs[1]); is("a store", [library.store, library.index, tabs[1].here, lit(library).length], ["", -1, true, 1]);
            yield* aim(covers[2]); is("the covers are the same", [library.store, library.index, lit(library).length], ["", 2, 1]);
            yield* aim(tabs[1]); tester.mouseClick(tabs[1], 20, 20, Qt.LeftButton, 0, -1); is("a press opens it", [library.store, lit(library).length], [tabs[1].modelData, 1]);
            m.page = "settings"; yield* rest(600);
            const settings = m.top, sections = keys(settings).slice(0, settings.sections.length);
            yield* aim(sections[6]); is("a section", [settings.index, sections[6].here, sections[0].current, lit(settings).length], [0, true, true, 1]);
            tester.mouseClick(sections[6], 20, 20, Qt.LeftButton, 0, -1); is("a press opens it", settings.index, 6);
            yield* rest(600);
            const line = keys(settings).slice(settings.sections.length).find(k => k.toggled >= 0 || k.opens || k.value);
            yield* aim(sections[2]); yield* aim(line); is("a line on the right", [settings.index, settings.inside, line.here, sections[6].current, lit(settings).length], [6, true, true, true, 1]);
            press("B"); is("back to the section", [settings.inside, sections[6].here, lit(settings).length], [false, true, 1]);
            yield* aim(sections[2]); press("d"); is("the controller goes on from what is lit", settings.index, 3);
        },
        "a long list stays where it is under the arrow, and the wheel moves it": function* () {
            const many = Array.from({ length: 40 }, (_, i) => ({ text: "Line " + i, what: () => { } }));
            m.asks.choose("Many", many); yield* rest(600);
            const list = within(m, p => p.pinned !== undefined && p.rows?.length === 40, [])[0], lines = keys(list), y = k => Math.round(k.mapToItem(null, 0, 0).y), was = y(lines[3]);
            yield* aim(lines[7]); yield* rest(500);
            is("the eighth line", [list.index, lit(list).length, y(lines[3]) - was], [7, 1, 0]);
            for (let i = 0; i < 6; i++) { tester.mouseWheel(m.contentItem, 100, 100, 0, 0, 0, -120, -1) } yield* rest(600);
            is("further down", [list.index, y(lines[3]) < was], [13, true]);
            const now = y(lines[3]);
            yield* aim(keys(list).find(k => k.text === "Line 14")); yield* rest(500); is("and there it stays again", [list.index, y(lines[3]) - now], [14, 0]);
        },
        "the arrow of the mouse goes as soon as a controller or a key is used": function* () {
            const arrow = parts(m.contentItem, p => typeof p.hide === "function" && p.rest !== undefined)[0], shape = () => parts(arrow, p => p.cursorShape !== undefined && p.acceptedButtons !== undefined)[0].cursorShape;
            is("when it opens", [arrow.shown, shape()], [false, Qt.BlankCursor]);
            for (const k of "rAYXSC") {
                arrow.shown = true;
                is("while the mouse is used", shape(), Qt.ArrowCursor);
                press(k);
                is("after " + k, [arrow.shown, shape()], [false, Qt.BlankCursor]);
                m.over = "";
                m.page = "home";
            }
        },
    })

    // --- where things are, on the sheet of 1920 by 1080
    property Component sound: Component { QtObject { property string name; property string description; property int volume: 32768; property bool muted: false } }
    readonly property var tester: TestEvent { }          // a mouse
    function* aim(p) {         // the mouse goes there, as a hand does it: in a few steps
        for (let i = 3; i >= 0; i--) { tester.mouseMove(p, p.width / 2 - 8 * i, p.height / 2 - i, -1, 0, 0) }
        yield* moments();
    }
    function keys(from: var): var { return parts(from, p => p.pointed !== undefined && p.toggled !== undefined && !p.head) }
    function tiles(): var { return parts(m.contentItem, p => p.side !== undefined && p.running !== undefined) }
    function lit(from: var): var { return parts(from, p => p.here === true && (p.pressed !== undefined || p.on !== undefined)) }        // what looks as if the controller were on it
    function words(): string { return parts(m.contentItem, p => typeof p.say === "function" && typeof p.icon === "string")[0]?.text ?? "" }        // what the small message at the edge says
    function parts(from: var, test: var): var { return !from.visible || from.opacity < 0.01 ? [] : [].concat(test(from) ? [from] : [], ...Array.from(from.children, c => parts(c, test))) }
    // Letters are drawn for the dots of the screen, so nothing may stretch them, not even for the moment in which a page comes or a button grows. This looks all the time, in every case
    function stretched(): void {
        for (const t of parts(m.contentItem, p => p.renderType !== undefined && p.lineHeight !== undefined && p.text)) {
            const shown = t.mapToItem(null, 0, 0, 1000, 1000).width / 1000;
            if (Math.abs(shown - 1) > 0.001 && !torn) { torn = true; say("“" + t.text.slice(0, 40) + "” is stretched by " + shown.toFixed(3)) }
        }
    }
    property bool torn: false
    property int looks: 0
    function on(p: var): rect { return p.mapToItem(m.top.parent, 0, 0, p.width, p.height) }
    function key(p: var): var { while (p && p.tall === undefined) { p = p.parent } return p }
    function middle(t: var): real { return t.mapToItem(m.top.parent, t.horizontalAlignment === Text.AlignHCenter ? t.width / 2 : t.contentWidth / 2, 0).x }
    function inside(page: var, loose: var): void {       // every word is in its line and in its card, and either all of it can be seen or nothing (LOOSE: covers may go on below the screen)
        for (const t of parts(page, p => typeof p.contentWidth === "number" && p.text)) {
            const place = t.mapToItem(m.top.parent, 0, 0, t.contentWidth, t.contentHeight), said = "“" + t.text.slice(0, 40) + "” ";
            if (place.x < 0 || place.x + place.width > 1920) { say(said + "leaves the screen") }
            for (let p = t.parent; p; p = p.parent) {
                const b = on(p);
                if ((p.tall !== undefined || p.radius !== undefined || p.room !== undefined) && (place.x < b.x || place.x + place.width > b.x + b.width + 0.5)) { say(said + "leaves its box") }
                if (p.clip && !loose && place.y + place.height > b.y && place.y < b.y + b.height && (place.y < b.y - 0.5 || place.y + place.height > b.y + b.height + 0.5)) { say(said + "is cut through") }
            }
        }
    }

    // --- what several of them begin with
    function* rest(ms: int) { const from = Date.now(); yield ["a rest", () => Date.now() - from >= ms] }
    function* moments() { for (let i = 0; i < 6; i++) { yield } }
    function* over(where: string) { yield* moments(); pass(10); yield [where, () => at === where] }           // the wait for a next window of the game is over
    // Presses and windows in an order that nobody thought of, the same one for the same number
    function* anything(seed: int) {
        const rnd = k => { seed = (seed * 48271) % 2147483647; return seed % k }, log = [];
        const programs = [["steam_app_400", 11, "app-steam-app400-7.scope"], ["steam_app_620", 12, "app-steam-app620-8.scope"], ["clay", 13, "app-heroic@1.service"], ["steam", 14, "app-steam@1.service"],
            ["discord", 15, "app-discord@1.service"], ["kate", 16, "app-org.kde.kate@1.service"], ["ksshaskpass", 17, "app-x@1.service"], ["zenity", 18, "app-steam@1.service"]];
        const isGame = name => programs.slice(0, 3).some(p => p[0] === name), broken = what => { say(what + " at " + at + " after " + log.slice(-16).join("")); return true };
        m.trial = true;                  // the power stays on
        for (let i = 0; i < 1500; i++) {
            const k = rnd(40), one = programs[rnd(programs.length)], over = m.over, closed = Pc.of("close").length;
            if (k < 3) { if (Pc.windows.at(one[0]) < 0) { open(...one, rnd(2) === 0); log.push("[+" + one[0] + "]") } }
            else if (k < 5) { close(one[0]); log.push("[-" + one[0] + "]"); if (!m.active && !Pc.windows.active()) { inFront(mine) } }
            else if (k === 5) { pass(rnd(12) / 2); log.push("w") }
            else if (k === 6) { Pc.deaf = !rnd(3) }
            else {
                const key = "lllrrrrruudddAAAAABBXXYSCCCHHHHHHH"[k - 7];
                if (key === "A" && (m.over === "leaving" || m.over === "sure" && m.top.answers[1].text === "Desktop")) { continue }
                press(key);
                log.push(key);
            }
            if (!rnd(5)) { yield }
            const now = Pc.of("close").slice(closed).map(c => c[0]).filter(isGame);
            if (now.length && !["change", "sure"].includes(over) && broken("a game was closed without a question: " + now)) { return }
            if (typeof m.top?.move !== "function" || typeof m.top?.act !== "function" || typeof m.top?.refuse !== "function") { broken("nothing answers the controller"); return }
            if (["change", "quit"].includes(m.over) && !m.running && broken("a question without a game")) { return }
            if (m.face === "switch") {
                const names = m.top.cards.map(c => c.key);
                if (!["home", "desktop", ...names].includes(m.top.key) && broken("the controller is on nothing: " + m.top.key)) { return }
                if (m.top.cards.some(c => ["plasmashell", mine].includes(c.name)) && broken("a card of a window that nobody goes to")) { return }
                if (new Set(names).size !== names.length && broken("a card twice")) { return }
            }
        }
        log.push(" END ");
        yield ["the first press that counts after a game has closed", () => Date.now() - m.closed > 1000];
        for (let i = 0; i < 12 && at !== "home/-"; i++) { const keys = !m.ours ? "H" : m.over === "switch" ? "rrrrrrrrrrlA" : "B"; log.push(at + " " + keys + " "); press(keys); yield* moments() }
        if (at !== "home/-") { broken("no way home") }
        is("the way home from everywhere", at, "home/-");
        ends = quits;
    }
    function* pick(what: string, key: string) {
        const row = m.top.row, to = row.findIndex(e => e.id === what || e.page === what);
        for (let i = 0; i < row.length && m.top.index !== to; i++) { press(m.top.index < to ? "r" : "l") }
        press(key || "A");
        yield* moments();                // the answer of the service takes its way
    }
    function* answer(what: string) {
        yield ["the answer " + what, () => m.top.answers?.some(a => a.what === what)];
        for (let i = 0; i < 5 && m.top.answers[m.top.index].what !== what; i++) { press("r") }
        press("A");
    }
    function* portal() {                 // a game is running, in front of a voice chat and of its launcher
        open("discord", 21, "app-discord@1.service", true);
        open("steam", 22, "app-steam@1.service", true);
        open("heroic", 23, "app-heroic@1.service", true);
        yield* moments();
        yield* pick("steam:400");
        is("asked for the game", asked("play"), [{ id: "steam:400" }]);
        const was = fills;
        fills = true;
        open("steam_app_400", 11, "app-steam-app400-7.scope");
        fills = was;
        yield ["the window of the game", () => m.there && !m.active];
        pass(1);                         // until then a game that has just opened is brought to the front by itself
    }
    function* launcher(id: string, shop: var, unit: string, name: string) {
        yield* pick(id);
        shop.forEach((window, i) => open(window, 31 + i, unit));
        yield* moments();
        is("running with the launcher's window", m.there, false);
        open(name, 41, unit);
        yield ["the game's window", () => m.there];
        press("C");
        yield ["the menu", () => at === "starting/menu" && m.active];
        press("X");
        yield* answer("end");
        yield ["the end of the game", () => Pc.windows.at(name) < 0];
        is("asked to close", Pc.of("close"), [[name]]);
    }
    function* picture() {
        if (m.page !== "settings") { yield* pick("settings"); press("dddr") }
        yield ["the TV's lines", () => m.top.ready];
        m.asks.picture({ name: "TV", mode: "2" }, () => { });
        yield ["the question", () => at === "settings/keep"];
    }
    function* question() {               // KWin's own, when a program holds it up
        Pc.notices.append({ notificationId: 7, urgency: 4, summary: "", body: "The following applications did not close:\nkate", desktopEntry: "", hints: { "x-kde-eventId": "cancellogout" }, actionNames: { 0: "stop", 1: "go on", length: 2 } });
        yield ["our question in its place", () => m.over === "sure"];
    }
    function* wifi() {
        yield* pick("settings");
        yield ["the networks", () => !!Pc.networks];
        Pc.networks.append({ Type: 14, DeviceName: "wlan0", DevicePath: "/dev/1", SpecificPath: "/ap/1", ItemUniqueName: "Home", Ssid: "Home", Uuid: "", ConnectionPath: "", ConnectionState: 4, SecurityType: 7, Signal: 80 });
        yield* moments();
        press("rdA");
        yield ["the keyboard", () => m.over === "typing"];
        m.top.add("wrong password");
        press("S");
        yield* moments();
    }

    // --- one after the other
    property int quits: 0                // how often console mode has ended itself: Qt asks every window first, and this one says no
    property int ends: 0                 // how often this case wants it to
    property Window elsewhere: Window { width: 40; height: 40; visible: true; onClosing: close => { close.accepted = false; all.quits++ } }
    property Component main: Main { }
    property Component intro: Window { width: 40; height: 40; visible: true; onVisibleChanged: if (!visible) { Pc.note("intro", "closed") } }        // for Intro.qml, which app.py shows first
    function begin(): void {
        if (++n >= names.length) { console.warn("END", names.length, "cases,", bad, "bad"); Qt.exit(bad || !n ? 1 : 0); return }
        Pc.reset();
        BluezQt.Manager.bluetoothBlocked = false;       // the presses at random may have turned it off
        Pc.answers = { alone: () => { Pc.plasma = false; return { alone: true } }, desktop: () => { Pc.plasma = true; return { desktop: true } }, games: { games: games, left_out: [] }, screen: { name: "TV", mode: "1", modes: [], hdr: null, vrr: null }, security: { look: "pass", title: "Everything is on", text: "", attention: [] } };
        wrong = [];
        quits = ends = 0;
        fills = false;
        since = Date.now();
        torn = false;
        opens();
        run = null;
        until = ["the home screen", () => m.active && m.top.ready && Pc.listening === "all" && m.shell];
        step.start();
    }
    function opens(): void {
        Look.began = Date.now();
        Look.intro = names[n].startsWith("the ring") ? intro.createObject(all) : null;
        if (names[n].startsWith("the ring on") || names[n].startsWith("the picture and the name")) { Pc.longest = 200 }
        m = main.createObject(null, { bye: code => { quits++; Pc.note("ends", code) } });
        Pc.windows.append({ IsWindow: true, AppId: mine, AppName: "Console mode", AppPid: 5, WinIdList: "win5", IsActive: true, IsFullScreen: true, IsMaximized: false, IsMaximizable: true, IsFullScreenable: true, IsMinimized: false, StackingOrder: ++Pc.windows.layers, display: "TGOS", LauncherUrlWithoutIcon: "" });
        m.requestActivate();
    }
    function* whole(name: string) { yield* cases[name](); yield* moments() }         // it ends a moment after it has decided to
    function finish(): void {
        is("how often console mode ended itself", quits, ends);
        if (wrong.length) { bad++ }
        console.warn(wrong.length ? "BAD" : "ok", names[n], ...(wrong.length ? ["—", wrong.join("; "), "(" + at + ")"] : []), Date.now() - since, "ms");
        m.destroy();
        m = null;
        Qt.callLater(begin);
    }
    property Timer step: Timer {
        interval: 1; repeat: true
        onTriggered: {
            if (all.m && ++all.looks % 5 === 0) { all.stretched() }
            if (all.until && !all.until[1]()) {
                if (Date.now() - all.since < 8000) { return }
                all.say("waited in vain for " + all.until[0]);
                stop(); all.finish(); return;
            }
            all.until = null;
            try {
                if (!all.run) { all.run = all.whole(all.names[all.n]) }
                const got = all.run.next();
                if (got.done) { stop(); all.finish() } else { all.until = got.value ?? null; all.since = Date.now() }
            } catch (e) { all.say(String(e) + " " + e.stack); stop(); all.finish() }
        }
    }
    Component.onCompleted: begin()
}
