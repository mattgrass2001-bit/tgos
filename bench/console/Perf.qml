// Uses the console mode's own screens the way a person does, one step after the other, and writes down when. bench/consoleperf.py starts it and reads the log.
// Before each step the picture rests, so the first frame after a press is the answer to that press. From then on a dot asks for a frame at every refresh, so a gap between two frames is a hitch.
import QtQuick
import "../../packaging/console/qml"

Main {
    id: m
    trial: true
    property int at: -1
    property bool waiting: false         // pressed, no frame yet
    function tap(): void { press(true); press(false) }
    readonly property var steps: [
        ["home: next game", () => go(1, 0)], ["home: next game again", () => go(1, 0)], ["home: run along", () => go(1, 0), 6], ["home: run back", () => go(-1, 0), 8],
        ["library: open", () => choose("library")], ["library: down", () => go(0, 1)], ["library: right", () => go(1, 0)], ["library: scroll down", () => go(0, 1), 12], ["library: scroll up", () => go(0, -1), 14],
        ["library: next tab", () => go(1, 0)], ["library: next tab again", () => go(1, 0)], ["library: last tab", () => go(1, 0)], ["library: back to all", () => { go(-1, 0); go(-1, 0); go(-1, 0) }],
        ["game page: finger down", () => { go(0, 1); go(1, 0) }], ["game page: open", more], ["game page: next button", () => go(1, 0)], ["game page: close", back],
        ["menu: open", center], ["menu: down", () => go(0, 1)], ["menu: next row", () => go(0, 1)], ["menu: close", back],
        ["switcher: open", () => { over = "switch" }], ["switcher: next", () => go(1, 0)], ["switcher: run along", () => go(1, 0), 8], ["switcher: run back", () => go(-1, 0), 9], ["switcher: a program closes", () => { top.cards = open.slice(1) }], ["switcher: close", back],
        ["power: open", () => { over = "power" }], ["power: next", () => go(1, 0)], ["power: close", () => { over = "" }], ["home: come back", back],
        ["notice: comes", () => asks.say("Connected to the lab", "wifi")], ["settings: open", () => choose("settings")], ["settings: Bluetooth", () => go(0, 1)], ["settings: Sound", () => go(0, 1)], ["settings: TV and picture", () => go(0, 1)], ["settings: Updates", () => go(0, 1)],
        ["settings: Security", () => go(0, 1)], ["settings: Console mode", () => go(0, 1)], ["settings: into the page", () => go(1, 0)], ["settings: next line", () => go(0, 1)], ["settings: out of it", back], ["settings: run back up", () => go(0, -1), 6],
        ["list: open", () => asks.choose("Resolution", sizes)], ["list: next", () => go(0, 1)], ["list: run down", () => go(0, 1), 12], ["list: close", back],
        ["typing: open", () => asks.type({ title: "Password for the lab", secret: true, least: 8, most: 64 }, () => { })], ["typing: next key", () => go(1, 0)], ["typing: run along", () => go(1, 0), 8], ["typing: a letter", tap], ["typing: a space", more], ["typing: close", back],
        ["settings: close", back]]
    readonly property var sizes: Array.from({ length: 16 }, (_, i) => ({ text: `${1280 + 160 * i} × ${720 + 90 * i}`, marked: i === 7, what: () => { } }))

    property var open: []                // made-up windows with the pictures of the first games: nothing else is open here
    function invent(): void {
        open = top.games.slice(0, 7).map((g, i) => ({ key: `w${i}`, name: g.name, below: i % 3 ? "" : "Running", image: g.wide || g.hero || g.tall || "", icon: null }));
        over = "switch";
        top.cards = open;
        over = "";
    }

    function next(): void {
        dot.on = false;
        if (++at < steps.length) { rest.start() } else { console.log("PERF still"); still.start() }
    }
    function step(): void {
        const s = steps[at];
        repeat.left = (s[2] ?? 1) - 1;
        waiting = true;
        console.log("PERF step", s[0]);
        s[1]();
        if (repeat.left) { repeat.start() }
        look.start();
    }
    onFrameSwapped: if (waiting) { waiting = false; dot.on = true }
    Component.onCompleted: begin.start()
    Timer { id: begin; interval: 2500; onTriggered: { m.invent(); m.next() } }
    Timer { id: rest; interval: 700; onTriggered: m.step() }
    Timer { id: repeat; property int left: 0; interval: 90; repeat: true; onTriggered: { m.steps[m.at][1](); if (--left <= 0) { stop() } } }        // a direction that is held
    Timer { id: look; interval: 700 + 90 * repeat.left; onTriggered: { console.log("PERF end"); m.next() } }
    Timer { id: still; interval: 5000; onTriggered: { console.log("PERF done"); Qt.exit(0) } }                                               // nobody presses anything: nothing may be drawn
    Rectangle { id: dot; property bool on: false; width: 1; height: 1; color: even ? "#08090d" : "#07090d"; property bool even: false; FrameAnimation { running: dot.on; onTriggered: dot.even = !dot.even } }
}
