// What every page of the settings has. `rows` are the lines (Rows.qml), `note` stands below them, `wait` shows the shapes of lines until they are read.
import QtQuick

Item {
    id: base
    property var host                    // the window: ask, choose, type, say, keep, power, desktop (Main.qml)
    property var said: null              // what the service answered
    property bool wait: false
    property string note
    property var rows: []
    property var life: ({ over: false })
    Component.onDestruction: life.over = true
    // An answer that comes after the page was left is dropped
    function ask(what: string, value: var, done: var): void { const mine = life; host.ask(what, value, answer => { if (!mine.over) { done(answer) } }) }
}
