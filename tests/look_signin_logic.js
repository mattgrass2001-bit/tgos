/* Runs what TGOS's lock page decides (Lock.qml) without a screen: its functions, its handlers and its timers as they stand in the file, against a password check that behaves like
   KDE's: it asks inside a signal and takes the answer only after it, asks for nothing while a wrong password's two seconds run, and can be told to hang or to ask twice.
   test_look_signin.py starts it: node look_signin_logic.js Lock.qml. It prints one line of JSON per case. */
"use strict";
const text = require("fs").readFileSync(process.argv[2], "utf8").replace(/(^|\s)\/\/.*$/gm, "$1").replace(/\/\*[\s\S]*?\*\//g, "");

function block(from) {                       // from an opening brace to the one that closes it
    let depth = 0;
    for (let at = from; at < text.length; at++) {
        if (text[at] === "{") { depth++ } else if (text[at] === "}" && --depth === 0) { return text.slice(from, at + 1) }
    }
    throw new Error("no end");
}
const parts = body => {                      // "a: 1; b: { ... }" in its pieces
    const found = [""];
    let depth = 0;
    for (const sign of body) {
        if ("{([".includes(sign)) { depth++ }
        if ("})]".includes(sign)) { depth-- }
        if (depth === 0 && (sign === ";" || sign === "\n")) { found.push("") } else { found[found.length - 1] += sign }
    }
    return found.map(one => one.trim()).filter(one => one);
};
const functions = [...text.matchAll(/function (\w+)\(([^)]*)\)(?:: \w+)? \{/g)].map(m => [m[1], `(${m[2].replace(/: \w+/g, "")}) => ${block(m.index + m[0].length - 1)}`]);
const handler = name => {
    const m = new RegExp(`\\n {8}${name}: (.*)`).exec(text);
    return `() => ${m[1].startsWith("{") ? block(m.index + m[0].length - m[1].length) : `{ ${m[1]} }`}`;
};
const timers = [...text.matchAll(/\n {4}Timer \{/g)].map(m => parts(block(m.index + m[0].length - 1).slice(1, -1)));

const Shared = { secret: "", asked: false, sent: false, more: false, early: false, held: false };
let later = [], out = [], screens = [], quit = false;
const Qt = { callLater: go => later.push(go), quit: () => { quit = true } };
const check = {
    prompt: "", promptForSecret: "", hadPrompt: false, authenticatorTypes: 0, blank: false, inPasswordDelay: false, unlocked: false, passes: ["right"],
    running: false, pending: false, at: 0, delay: 0, got: [], lost: 0, hangs: 0, silent: false, takes: 2000, now: 0, refused: -9999, quick: 0, off: false,
    startAuthenticating() { if (!this.running && !this.delay && !this.off) { this.running = true; this.at = 0; this.hadPrompt = false; if (this.hangs > 0) { this.hangs-- } else { this.soon = 100 } } },
    stopAuthenticating() { this.running = this.pending = false; this.soon = 0 },
    ask() {
        this.promptForSecret = this.at ? "Code: " : "Password: ";
        this.hadPrompt = true;
        tell("onPromptForSecretChanged");
        this.pending = true;                 // only now: an answer inside the signal is lost (KI-630)
    },
    respond(answer) {
        if (!this.pending) { this.lost++; return }
        this.pending = false;
        this.got.push(answer);
        if (this.silent) { return }
        if (answer !== this.passes[this.at]) {
            this.running = false;
            this.delay = this.takes;
            this.inPasswordDelay = true;
            tell("onLoginFailedDelayStarted", 0);
        } else if (++this.at < this.passes.length) {
            this.soon = 100;
        } else {
            this.running = false;
            tell("onSucceeded");
        }
    },
    // as PamAuthenticator does: five refusals in a row, each less than two seconds after the one before, and it is off for good
    count() { this.quick = this.now - this.refused < 2000 ? this.quick + 1 : 0; this.off ||= this.quick > 3; this.refused = this.now },
    pass(ms) {
        this.now += ms;
        if (this.soon && (this.soon -= ms) <= 0) {
            this.soon = 0;
            if (this.blank) { this.running = false; this.hadPrompt = true; tell("onSucceeded") } else { this.ask() }       // the check for fingers has said something, for example that there is no reader
        }
        if (this.delay && (this.delay -= ms) <= 0) { this.delay = 0; this.inPasswordDelay = false; this.count(); tell("onFailed", 0) }
    },
};
const tell = (name, ...told) => screens.forEach(one => one[name]?.(...told));

function screen() {
    const front = {
        words: { wrong: "WRONG", slow: "SLOW" }, message: "", bad: false, secretShown: false, corner: { open: false, close() {} }, held: "", typing() {},
        clear() { this.secret = "" },
        get secret() { return this.held },
        set secret(now) { if (now !== this.held) { this.held = now; page.typed() } },
    };
    const page = {
        front, Shared, Qt, authenticator: check, active: false, awake: false, waiting: false, asked: false, sent: false, open: false, way: { passwordField: true, expectingPrompt: true, showPrompt: false },
        Window: {}, Keyboards: { KWinVirtualKeyboard: { visible: false } }, rest: { restart() { this.left = 0 } }, quiet: { restart() {} },
    };
    page.root = page;
    const made = (code, ...inside) => new Function("page", "front", "timer", `${["page", ...inside].map(one => `with (${one}) `).join("")} { return ${code} }`)(page, front, inside.timer);
    for (const [name, code] of functions) { if (!["take"].includes(name) && !(name in page)) { page[name] = made(code) } }
    page.typed = made(handler("onSecretChanged"), "front");
    page.left = made(handler("onActiveChanged"));
    const sent = made(handler("onSent"), "front");
    // the field's Return goes through Front.qml first
    page.enter = () => { if (!page.awake) { page.wake() } else if (!(Shared.sent || page.waiting)) { sent() } };
    page.timers = timers.map(lines => {
        const timer = { left: 0 };
        for (const line of lines) { const own = /^property \w+ (\w+): (.*)$/.exec(line); if (own) { timer[own[1]] = eval(own[2]) } }
        const code = name => { const line = lines.find(one => one.startsWith(name + ":")); return line?.slice(name.length + 1).trim() };
        const one = body => new Function("page", "timer", `with (page) with (timer) { return ${body} }`).bind(null, page, timer);
        const go = code("onTriggered"), named = code("id");
        if (named === "rest" || named === "quiet") { return { pass() {} } }        // sleeping again and the end of a message are looked at on the screen
        const running = one(code("running")), interval = one(code("interval"));
        const act = new Function("page", "timer", `with (page) with (timer) { ${go.startsWith("{") ? go.slice(1, -1) : go} }`).bind(null, page, timer);
        let done = false;
        return { pass(ms) {
            if (!running()) { timer.left = 0; done = false; return }
            timer.left += ms;
            if (!done && timer.left >= interval()) { timer.left = 0; done = code("repeat") !== "true"; act() }
        } };
    });
    screens.push(page);
    return page;
}
function pass(ms) {
    for (let gone = 0; gone < ms && !quit; gone += 50) {
        check.pass(50);
        screens.forEach(one => one.timers.forEach(timer => timer.pass(50)));
        mirror();
        while (later.length) { later.shift()() }
    }
}
const mirror = () => screens.forEach(one => { if (one.front.secret !== Shared.secret) { one.front.secret = Shared.secret } });
const type = (one, letters) => { one.front.secret = letters; mirror() };
const cases = {
    "the right password, sent before the check asks"() { const a = screen(); type(a, "right"); a.enter(); pass(1000) },
    "a wrong one, and the right one at once"() { const a = screen(); type(a, "wrong"); pass(500); a.enter(); pass(100); type(a, "right"); a.enter(); pass(4000) },
    "nothing typed"() { const a = screen(); a.wake(); pass(500); a.enter(); pass(1000); out.awake = a.awake; out.waiting = a.waiting },
    "a code after the password"() {
        check.passes = ["right", "123"];
        const a = screen();
        type(a, "right"); a.enter(); pass(1000);
        out.field = a.front.secret; out.says = a.front.message; out.early = quit;
        type(a, "123"); a.enter(); pass(1000);
    },
    "a check that does not ask at first"() { check.hangs = 2; const a = screen(); type(a, "right"); a.enter(); pass(20000) },
    "a check that never decides"() { check.silent = true; const a = screen(); type(a, "right"); a.enter(); pass(20000); out.says = a.front.message; pass(50000); check.silent = false; out.field = a.front.secret; type(a, "right"); a.enter(); pass(2000) },
    "a screen that comes while the check waits"() { const a = screen(); a.wake(); pass(500); const b = screen(); type(b, "right"); b.enter(); pass(1000) },
    "Return twice"() { const a = screen(); type(a, "wrong"); pass(500); a.enter(); a.enter(); pass(50); a.enter(); pass(4000); type(a, "right"); a.enter(); pass(3000) },
    "somebody hammers on the keys"() {
        check.takes = 1000;                  // the system's delay is two seconds, give or take a half
        const a = screen();
        for (let n = 0; n < 400; n++) { type(a, "a"); a.enter(); pass(100) }
        pass(3000);
        check.got = [];
        type(a, "right"); a.enter(); pass(4000);
    },
    "the pointer goes to another screen after Return"() { const a = screen(); screen(); type(a, "right"); pass(500); check.silent = true; a.enter(); a.left(); out.checked = check.running; out.awake = a.awake; a.waiting = Shared.sent = false; a.left(); out.after = a.awake },
    "Return on a page that sleeps"() { const a = screen(); a.enter(); pass(1000); out.awake = a.awake; out.field = a.front.secret },
    "no password is set"() { check.blank = true; const a = screen(); a.wake(); pass(1000); out.button = a.open; out.early = quit; a.enter() },
    "no password is set, and something was sent at once"() { check.blank = true; const a = screen(); type(a, "x"); a.enter() },
    "a finger"() { check.blank = true; check.authenticatorTypes = 1; const a = screen(); a.wake() },
    "letters typed on another screen"() { const a = screen(), b = screen(); type(a, "ri"); pass(500); out.awake = [a.awake, b.awake]; out.field = b.front.secret },
};
const which = process.argv[3];
out = {};
cases[which]();
pass(200);
console.log(JSON.stringify({ ...out, open: quit, got: check.got, lost: check.lost }));
