// What every page of the settings has. `rows` are the lines (Rows.qml), `note` stands below them, `wait` shows the shapes of lines until they are read.
import QtQuick

Item {
    id: base
    property var host                    // the window: ask, choose, type, say, picture, question, restart, desktop, active, controller, running (Main.qml)
    property var said: null              // what the service answered
    property bool wait: false
    property string note
    property var rows: []
    property var life: ({ over: false })
    Component.onDestruction: life.over = true
    function closing(): void { }         // the page is about to go
    // A name that somebody else gave: to a device in reach, a network, a sound card. One line, whatever is in it
    function plain(name: string): string { return name.replace(/[\u0000-\u001f\u007f-\u009f\u200b-\u200f\u2028-\u202e\u2060-\u206f\ufeff]+/g, " ").trim() }
    // An answer that comes after the page was left is dropped
    function ask(what: string, value: var, done: var): void { const mine = life; host.ask(what, value, answer => { if (!mine.over) { done(answer) } }) }
}
