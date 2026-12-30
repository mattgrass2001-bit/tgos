// Presses everything at random, in the console mode's own screens. LAB ONLY, IN A VM: it changes the resolution, forgets networks and takes devices away.
//   seed=N       the order of the presses; the same one gives the same order
//   steps=N      how many
// It says BAD with the last presses when the screens are in a state that no person should get into, and at the end where it has been.
import QtQuick
import "file:///usr/share/tgos/console"

Main {
    id: m
    trial: true
    property int seed: +(Qt.application.arguments.find(a => a.startsWith("seed="))?.slice(5) ?? 1)
    property int left_: +(Qt.application.arguments.find(a => a.startsWith("steps="))?.slice(6) ?? 5000)
    property int n: 0
    property var log: []
    property var seen: ({})
    readonly property var questions: ({ menu: 1, power: 1, change: 1, quit: 1, choice: 1, typing: 1, keep: 1, notes: 1, notice: 1, sure: 1, leaving: 1, switch: 1 })

    function rnd(k: int): int { seed = (seed * 48271) % 2147483647; return seed % k }
    function bad(what: string): void { console.warn("BAD", n, what, "page", page, "over", over || "-", "running", running?.id ?? "-", "last", log.slice(-14).join(" ")) }
    function check(): void {
        const at = page + "/" + (over || "-");
        seen[at] = (seen[at] ?? 0) + 1;
        if (!["home", "library", "game", "starting", "settings"].includes(page)) { bad("no such page") }
        if (over && !questions[over]) { bad("no such question") }
        if ((over === "change" || over === "quit") && !running) { bad("a question without a game") }
        if (visiting && !laid && !over) { Qt.callLater(m.left) }          // the last thing that lay over the program has just gone, and the program comes to the front once this press is over
        else if (visiting && !laid && over !== "menu" && over !== "switch" && over !== "change" && over !== "quit" && over !== "power" && over !== "notes" && over !== "sure") { bad("visiting without a menu") }
        else if (visiting && !laid && !running && over !== "switch" && over !== "sure") { bad("visiting nobody") }
        if (over === "notice" && !noticesItem?.waiting.length) { bad("a notice without words") }
        if (typeof top?.move !== "function" || typeof top?.act !== "function" || typeof top?.refuse !== "function") { bad("nothing answers the controller") }
        if (top?.index !== undefined && Array.isArray(top?.row) && top.index >= Math.max(1, top.row.length)) { bad("on " + top.index + " of " + top.row.length) }
    }
    function left(): void { if (visiting && !laid && !over) { bad("visiting without a menu") } }
    function shake(): void {             // a stand-in for KDE's list of windows: games open late, never, twice, and close by themselves
        const w = windowsItem, news = noticesItem;
        if (over === "menu" && !rnd(4)) { choose(["power", "quit", "library", "settings", "desktop", "switch"][rnd(6)]); return }      // the far rows of the menu, more often than the way there leads to them
        if (news && !over && page !== "starting" && !rnd(9)) { news.waiting = news.waiting.concat({ id: -1, urgent: false, title: "Something was found", text: "It is not bad." }); over = "notice"; return }
        if (!w || w.standIn !== true || rnd(3)) { return }
        w.playing = !w.playing;
    }
    Timer {
        interval: 5; repeat: true; running: true
        onTriggered: { for (let i = 0; i < 3; i++) {
            if (m.left_-- <= 0) { running = false; end.start(); return }
            m.n++;
            const k = m.rnd(26), what = k < 4 ? "l" : k < 8 ? "r" : k < 10 ? "u" : k < 13 ? "d" : k < 16 ? "+" : k < 19 ? "-" : k === 19 ? "B" : k === 20 ? "Y" : k === 21 ? "X" : k === 22 ? "C" : k === 23 ? "S" : k === 24 ? "H" : "w";
            m.log.push(what);
            if (m.log.length > 40) { m.log.shift() }
            const act = { l: () => m.go(-1, 0), r: () => m.go(1, 0), u: () => m.go(0, -1), d: () => m.go(0, 1), "+": () => m.press(true), "-": () => m.press(false), B: m.back, Y: m.more, C: m.center, H: m.tasks, X: m.cross, S: m.begin, w: m.shake }[what];
            act();
            m.check();
            if (m.n % 2000 === 0) { console.warn("at", m.n) }
        } }
    }
    Timer {                              // from everywhere, B leads back to the home screen
        id: end
        property int pressed_: 0
        interval: 1500
        onTriggered: {
            for (let i = 0; i < 12 && !(m.page === "home" && !m.over); i++) { m.back(); pressed_++ }
            console.warn("END", m.n, "presses,", "B", pressed_, "times,", m.page, m.over || "-", JSON.stringify(m.seen));
            Qt.quit();
        }
    }
}
