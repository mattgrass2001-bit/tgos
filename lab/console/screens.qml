// The screens of console mode on a PC that is made up (pc/): somebody presses buttons, windows open and close, and each case says what has to come of it. screens.py runs it.
import QtQuick
import tgos.pc

QtObject {
    id: all
    readonly property string mine: "org.tgos.Console"
    readonly property var wanted: Qt.application.arguments.slice(1)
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
    function press(keys: string): void {
        for (const k of keys) {
            const way = { l: [-1, 0], r: [1, 0], u: [0, -1], d: [0, 1] }[k];
            if (way) { Pc.tell("org.tgos.Pad1", "Go", ...way) }
            else if (k === "A") { Pc.tell("org.tgos.Pad1", "Press", true); Pc.tell("org.tgos.Pad1", "Press", false) }
            else { Pc.tell("org.tgos.Pad1", "Key", { B: "back", X: "x", Y: "more", S: "start", C: "center" }[k]) }
        }
    }
    function open(name: string, pid: int, unit: string, behind: bool): void {        // a window opens, in front of everything unless it is BEHIND
        const answers = Pc.answers, known = answers.unit;
        Pc.answers = Object.assign({}, answers, { unit: v => v.pid === pid ? { unit: unit } : known ? known(v) : { unit: "" } });
        Pc.windows.append({ IsWindow: true, AppId: name, AppName: name, AppPid: pid, WinIdList: "win" + pid + "-" + Pc.windows.count, IsActive: false, IsFullScreen: false, display: name, LauncherUrlWithoutIcon: "" });
        if (!behind) { inFront(name) }
    }
    function close(name: string): void { const at = Pc.windows.at(name); if (at >= 0) { Pc.windows.remove(at) } }
    function inFront(name: string): void { Pc.windows.front(name); if (name === mine) { m.requestActivate() } else { elsewhere.requestActivate() } }
    property Connections raised: Connections { target: Pc; function onRaised(name: string): void { all.inFront(name) } }
    property Connections came: Connections { target: all.m; function onActiveChanged(): void { if (all.m.active) { Pc.windows.front(all.mine) } } }
    // Time goes by at once: everything that waits for a time that is over by then goes off, in its turn
    function timers(from: var, found: var): var {
        if (!from) { return found }
        if (typeof from.interval === "number" && typeof from.triggered === "function") { found.push(from) }
        const inside = from.data;
        for (let i = 0; i < (inside?.length ?? 0); i++) { timers(inside[i], found) }
        return found;
    }
    function pass(seconds: real): void {
        const at = new Map(), end = seconds * 1000;
        let now = 0;
        for (let i = 0; i < 1000; i++) {
            const here = timers(m, []).filter(t => t.running);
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
        "the window of a launcher is not the game": function* () {
            press("rr");
            yield* pick("heroic:gog:7");
            open("heroic", 31, "app-heroic@1.service");
            yield* moments();
            is("running with the launcher's window", m.there, false);
            open("clay.exe", 32, "app-heroic@1.service");
            yield ["the game's window", () => m.there];
            press("C");
            yield ["the menu", () => at === "starting/menu" && m.active];
            press("X");
            yield* answer("end");
            yield ["the end of the game", () => Pc.windows.at("clay.exe") < 0];
            is("asked to close", Pc.of("close"), [["clay.exe"]]);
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
            press("BS");
            is("the menu", at, "home/menu");
            press("B");
            is("back from the menu", at, "home/-");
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
            yield ["the end of console mode", () => quits === 1];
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
    })

    // --- what several of them begin with
    function* moments() { for (let i = 0; i < 6; i++) { yield } }
    function* over(where: string) { yield* moments(); pass(10); yield [where, () => at === where] }           // the wait for a next window of the game is over
    function* pick(what: string) {
        const row = m.top.row, to = row.findIndex(e => e.id === what || e.page === what);
        for (let i = 0; i < row.length && m.top.index !== to; i++) { press(m.top.index < to ? "r" : "l") }
        press("A");
        yield;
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
        open("steam_app_400", 11, "app-steam-app400-7.scope");
        yield ["the window of the game", () => m.there && !m.active];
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
    property Window elsewhere: Window { width: 40; height: 40; visible: true; onClosing: close => { close.accepted = false; all.quits++ } }
    property Component main: Main { }
    function begin(): void {
        if (++n >= names.length) { console.warn("END", names.length, "cases,", bad, "bad"); Qt.exit(bad || !n ? 1 : 0); return }
        Pc.reset();
        Pc.answers = { games: { games: games, left_out: [] }, screen: { name: "TV", mode: "1", modes: [], hdr: null, vrr: null } };
        wrong = [];
        quits = 0;
        since = Date.now();
        m = main.createObject(null);
        Pc.windows.append({ IsWindow: true, AppId: mine, AppName: "Console mode", AppPid: 5, WinIdList: "win5", IsActive: true, IsFullScreen: true, display: "TGOS", LauncherUrlWithoutIcon: "" });
        m.requestActivate();
        run = null;
        until = ["the home screen", () => m.active && m.top.ready && Pc.listening === "all"];
        step.start();
    }
    function finish(): void {
        if (wrong.length) { bad++ }
        console.warn(wrong.length ? "BAD" : "ok", names[n], ...(wrong.length ? ["—", wrong.join("; "), "(" + at + ")"] : []), Date.now() - since, "ms");
        m.destroy();
        m = null;
        Qt.callLater(begin);
    }
    property Timer step: Timer {
        interval: 1; repeat: true
        onTriggered: {
            if (all.until && !all.until[1]()) {
                if (Date.now() - all.since < 8000) { return }
                all.say("waited in vain for " + all.until[0]);
                stop(); all.finish(); return;
            }
            all.until = null;
            try {
                if (!all.run) { all.run = all.cases[all.names[all.n]]() }
                const got = all.run.next();
                if (got.done) { stop(); all.finish() } else { all.until = got.value ?? null; all.since = Date.now() }
            } catch (e) { all.say(String(e) + " " + e.stack); stop(); all.finish() }
        }
    }
    Component.onCompleted: begin()
}
