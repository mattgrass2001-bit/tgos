// A list of lines on a card, moved so that the one the controller is on can be seen. Each entry of `rows`:
//   key       what it is, so that the controller stays on it when others come and go
//   text, about, value, icon, own, level, toggled, marked, opens, busy      as in Key.qml
//   first     where the controller comes in; else the marked line, else the first that can be pressed
//   head      only a word above the lines that follow
//   act()     what a press does, false when it did nothing; turn(x) what left and right do, and says whether it did something. A line without either is only read.
//   slide(to) for a line with a level: the mouse has put it there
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
    property bool going: false           // a press moves the controller to another line. Only then the list slides: when others come and go, the line stays where it is on the screen
    property int last: 0
    property string missed: ""           // the line the controller was brought to, when that went away: when it comes back soon, the controller goes back to it, unless something was pressed meanwhile
    implicitHeight: lines.height

    property real pinned: -1             // the mouse is in the list. Then it stays where it is: with a list that slides, another line would come under the arrow, and so on
    signal pointed()
    function go(key: string): void { going = true; pinned = -1; at = key; going = false }
    function point(i: int): void { if (can(i)) { if (pinned < 0) { pinned = wanted } at = rows[i].key; pointed() } }
    function can(i: int): bool { const r = rows[i]; return !!r && !!(r.act || r.turn) }
    function step(from: int, y: int): int { for (let i = from + y; i >= 0 && i < rows.length; i += y) { if (can(i)) { return i } } return -1 }
    function enter(): bool {
        missed = "";
        const first = rows.findIndex(r => r.first), marked = rows.findIndex((r, i) => r.marked && can(i)), to = index >= 0 && can(index) ? index : first >= 0 ? first : marked >= 0 ? marked : step(-1, 1);
        if (to < 0) { return false }
        go(rows[to].key);
        return true;
    }
    function move(x: int, y: int): bool {
        missed = "";
        if (x) { const r = rows[index]; return !!r && !!r.turn && r.turn(x) }
        const to = step(index, y);
        if (to < 0) { return false }
        go(rows[to].key);
        return true;
    }
    function act(): bool { missed = ""; const r = rows[index]; return !!r && !!r.act && r.act() !== false }
    // When the line went away: the one that stands in its place now, or the nearest above. `index` can still be the one of the lines before
    function stay(): void {
        const is = rows.findIndex(r => r.key === at), first = missed === "", was = missed || at;
        if (missed !== "" && rows.some(r => r.key === missed)) { at = missed; return }
        if (is >= 0) { last = is; return }
        if (at === "") { return }
        let i = Math.min(last, rows.length - 1);
        while (i > 0 && !can(i)) { i-- }
        if (!can(i)) { i = step(-1, 1) }
        at = i >= 0 ? rows[i].key : "";
        missed = was;
        if (first) { forget.restart() }
    }
    onRowsChanged: stay()
    onIndexChanged: if (index >= 0) { last = index }
    onAtChanged: missed = ""
    Timer { id: forget; interval: 15000; onTriggered: list.missed = "" }

    // When there are more lines than fit, it ends after a whole one, and so does what is shown: no name lies across the edge of the card. While it moves, a line that is only partly there is fainter
    readonly property bool more: lines.height > height
    readonly property int pad: card ? 10 : 0
    readonly property real room: tall.value
    readonly property real end: {        // of the last line that is there as a whole, seen from the top
        let to = 0;
        for (let i = 0; more && i < each.count; i++) { const line = each.itemAt(i), y = line ? line.y + line.height + pad - wanted : 0; if (y <= height) { to = Math.max(to, y) } }
        return more ? to : lines.height;
    }
    Rectangle { visible: list.card && list.rows.length > 0; width: parent.width; height: room; radius: Look.tile; color: "#12ffffff"; border { width: 2; color: "#1affffff" } }
    Rectangle { visible: list.more; x: parent.width - (list.card ? 7 : -7); y: 20 + (room - 40 - height) * Math.max(0, Math.min(1, slide.value / (lines.height - room))); width: 4; height: (room - 40) * room / lines.height; radius: 2; color: Look.mute; opacity: 0.5 }
    Item {
        id: port
        x: -14
        width: parent.width + 28
        height: room
        clip: list.more
        Column {
            id: lines
            readonly property Item focused: list.index >= 0 && list.index < each.count ? each.itemAt(list.index) : null        // with another number of lines all of them are new
            x: 14; y: -slide.value
            width: list.width
            topPadding: list.pad
            bottomPadding: list.pad
            spacing: Look.gap
            Repeater {
                id: each
                model: list.rows.length
                Key {
                    required property int index
                    readonly property var row: list.rows[index] ?? ({})
                    x: list.pad
                    width: lines.width - 2 * x
                    opacity: list.more ? Math.pow(Math.max(0, Math.min(1, (y + height + lines.y) / height, (room - y - lines.y) / height)), 1.5) : 1
                    head: row.head ?? ""; text: row.text ?? ""; about: row.about ?? ""; value: row.value ?? ""; icon: row.icon ?? ""; own: row.own ?? null
                    level: row.level ?? -1; toggled: row.toggled ?? -1; marked: row.marked ?? false; opens: row.opens ?? false; busy: row.busy ?? false; current: row.current ?? false
                    here: list.here && list.index === index
                    pressed: here && list.held
                    calm: list.calm
                    onPointed: list.point(index)
                    onClicked: if (list.can(index)) { list.act() }
                    onSlid: to => { list.missed = ""; row.slide?.(to) }
                }
            }
        }
    }
    // where each line begins, as far as the list can be moved: up to the first one from which the rest fits
    readonly property var tops: { const all = []; for (let i = 0; i < each.count; i++) { const y = (each.itemAt(i)?.y ?? 0) - pad; all.push(y); if (lines.height - y <= height) { break } } return all }
    readonly property real wanted: {
        if (!more) { return 0 }
        if (pinned >= 0) { return tops.reduce((best, y) => Math.abs(y - pinned) < Math.abs(best - pinned) ? y : best, 0) }
        if (!lines.focused) { return 0 }
        const to = lines.focused.y + lines.focused.height / 2 - height / 2;
        return tops.reduce((best, y) => Math.abs(y - to) < Math.abs(best - to) ? y : best, 0);
    }
    Spring { id: slide; target: list.wanted; response: Look.slow; calm: list.calm || !list.going && !slide.running }
    Spring { id: tall; target: list.end; response: Look.slow; calm: list.calm || !list.going && !slide.running; Component.onCompleted: jump() }        // lines of two heights end at two places
}
