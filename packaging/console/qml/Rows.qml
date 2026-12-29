// A list of lines on a card, moved so that the one the controller is on can be seen. Each entry of `rows`:
//   key       what it is, so that the controller stays on it when others come and go
//   text, about, value, icon, level, toggled, marked, opens, busy      as in Key.qml
//   first     where the controller comes in; else the marked line, else the first that can be pressed
//   head      only a word above the lines that follow
//   act()     what a press does; turn(x) what left and right do, and says whether it did something. A line without either is only read.
import QtQuick

Item {
    id: list
    property var rows: []
    property string at                   // the key of the line that the controller is on
    property bool here: false            // the controller is in this list
    property bool held: false
    property bool calm: false
    property bool card: true
    readonly property int index: rows.findIndex(r => r.key === at)
    property int last: 0
    property string missed: ""           // the line the controller was on when it went away: when it comes back soon, the controller goes back to it
    implicitHeight: lines.height

    function can(i: int): bool { const r = rows[i]; return !!r && !!(r.act || r.turn) }
    function step(from: int, y: int): int { for (let i = from + y; i >= 0 && i < rows.length; i += y) { if (can(i)) { return i } } return -1 }
    function enter(): bool {
        const first = rows.findIndex(r => r.first), marked = rows.findIndex((r, i) => r.marked && can(i)), to = index >= 0 && can(index) ? index : first >= 0 ? first : marked >= 0 ? marked : step(-1, 1);
        if (to < 0) { return false }
        at = rows[to].key;
        return true;
    }
    function move(x: int, y: int): bool {
        if (x) { const r = rows[index]; return !!r && !!r.turn && r.turn(x) }
        const to = step(index, y);
        if (to < 0) { return false }
        at = rows[to].key;
        return true;
    }
    function act(): bool { const r = rows[index]; if (!r || !r.act) { return false } r.act(); return true }
    // the line went away: the one that stands in its place now, or the nearest above
    onRowsChanged: if (missed !== "" && rows.some(r => r.key === missed)) { at = missed } else if (index >= 0) { last = index } else if (at !== "") { const was = at; let i = Math.min(last, rows.length - 1); while (i > 0 && !can(i)) { i-- } if (!can(i)) { i = step(-1, 1) } at = i >= 0 ? rows[i].key : ""; missed = was; forget.restart() }
    onIndexChanged: if (index >= 0) { last = index }
    onAtChanged: missed = ""
    Timer { id: forget; interval: 15000; onTriggered: list.missed = "" }

    Rectangle { visible: list.card && list.rows.length > 0; anchors { left: parent.left; right: parent.right } y: Math.min(0, slide.value); height: Math.min(lines.height, list.height); radius: Look.tile; color: "#12ffffff"; border { width: 2; color: "#1affffff" } transform: Translate { y: -Math.min(0, slide.value) } }
    Item {
        anchors { fill: parent; margins: -14 }
        clip: lines.height > list.height
        Column {
            id: lines
            readonly property Item focused: list.index >= 0 ? each.itemAt(list.index) : null
            x: 14; y: 14 - slide.value
            width: list.width
            topPadding: list.card ? 10 : 0
            bottomPadding: list.card ? 10 : 0
            spacing: 4
            Repeater {
                id: each
                model: list.rows.length
                Key {
                    required property int index
                    readonly property var row: list.rows[index] ?? ({})
                    x: list.card ? 10 : 0
                    width: lines.width - 2 * x
                    head: row.head ?? ""; text: row.text ?? ""; about: row.about ?? ""; value: row.value ?? ""; icon: row.icon ?? ""
                    level: row.level ?? -1; toggled: row.toggled ?? -1; marked: row.marked ?? false; opens: row.opens ?? false; busy: row.busy ?? false; current: row.current ?? false
                    here: list.here && list.index === index
                    pressed: here && list.held
                    calm: list.calm
                    onClicked: if (list.can(index)) { list.at = row.key; list.act() }
                }
            }
        }
    }
    readonly property real wanted: !lines.focused || lines.height <= height ? 0 : Math.max(0, Math.min(lines.height - height, lines.focused.y + lines.focused.height / 2 - height / 2))
    Spring { id: slide; target: list.wanted; response: 0.34; calm: list.calm }
}
