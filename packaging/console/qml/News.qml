// The notices that wait, from the menu: each one as a card with the sign of who sent it and all of its words, the newest first. A press opens what the notice is about.
import QtQuick

Item {
    id: news
    property bool open: false
    property bool calm: false
    property bool held: false
    property var list: []                // [{id, title, text, from, icon, at: when it came, way: what a press opens, or ""}], from Notices.qml
    property real now: 0                 // for how long ago that was
    property int at: -1                  // the notice that the controller is on; -2: the line for all of them
    readonly property var one: list.find(n => n.id === at) ?? null
    readonly property var hints: (at === -2 ? [{ button: "yes", text: qsTr("Select") }] : [].concat(one?.way ? [{ button: "yes", text: qsTr("Open") }] : [], [{ button: "cross", text: qsTr("Clear") }])).concat([{ button: "no", text: qsTr("Back") }])
    signal chosen(var one)
    signal cleared(var ids)
    signal pressed()                     // beside them

    readonly property bool many: list.length > 1
    readonly property var order: list.map(n => n.id).concat(many ? [-2] : [])
    property int last: 0                 // where it stands among them, for the time after it is gone
    onAtChanged: { if (order.includes(at)) { last = order.indexOf(at) } arrange() }
    onOrderChanged: { fill(); if (!order.includes(at)) { at = list[Math.min(last, list.length - 1)]?.id ?? -1 } else { last = order.indexOf(at) } }
    onOpenChanged: if (open) { now = Date.now(); cards.clear(); fill(); at = list[0]?.id ?? -1; pinned = -1; slide.target = 0; fresh = true; arrange() }
    Timer { interval: 20000; repeat: true; running: news.open; onTriggered: news.now = Date.now() }

    property real pinned: -1             // the mouse is on them. Then they stay where they are, and no other one comes under the arrow by itself
    function point(id: int): void { if (pinned < 0) { pinned = slide.target } at = id }
    function move(x: int, y: int): bool {
        const to = order.indexOf(at) + y;
        if (!y || to < 0 || to >= order.length) { return nudge.go(x, y) }
        pinned = -1;
        at = order[to];
        return true;
    }
    function act(): void { if (at === -2) { clear(list.map(n => n.id)) } else if (one?.way) { chosen(one) } else { nudge.go(1, 0) } }
    function cross(): void { if (one) { clear([at]) } else { nudge.go(1, 0) } }
    // They leave to the side, and those below close the gap
    function clear(ids: var): void {
        for (let i = 0; i < cards.count; i++) { if (ids.includes(cards.get(i).id_)) { cards.setProperty(i, "gone", true) } }
        cleared(ids);
        sweep.restart();
    }
    // One entry for each card, so that the others stay the same when one comes or goes
    ListModel { id: cards }
    property var known: ({})
    function fill(): void {
        const all = Object.assign({}, known);
        for (const n of list) { all[n.id] = n }
        known = all;
        const here = id => { for (let i = 0; i < cards.count; i++) { if (cards.get(i).id_ === id) { return i } } return -1 };
        for (let i = 0; i < cards.count; i++) { if (!cards.get(i).gone && !list.some(n => n.id === cards.get(i).id_)) { cards.setProperty(i, "gone", true); sweep.restart() } }
        for (let i = list.length - 1; i >= 0; i--) { if (here(list[i].id) < 0) { cards.insert(0, { id_: list[i].id, gone: false }) } }
    }
    Timer { id: sweep; interval: 500; onTriggered: { for (let i = cards.count - 1; i >= 0; i--) { if (cards.get(i).gone) { cards.remove(i) } } } }
    function since(at: real): string {
        const minutes = Math.floor((now - at) / 60000);
        return minutes < 1 ? qsTr("Now") : minutes < 60 ? qsTr("%1 min ago").arg(minutes) : new Date(at).toLocaleTimeString(Qt.locale(), Locale.ShortFormat);
    }

    visible: show.value > 0
    enabled: open
    Spring { id: show; target: news.open ? 1 : 0; response: Look.slow; calm: news.calm }

    Scrim { anchors.fill: parent; opacity: show.value; onPressed: news.pressed() }
    Item {
        anchors { right: parent.right; top: parent.top; bottom: parent.bottom; margins: 54; bottomMargin: 128 }
        width: 760
        opacity: show.value
        transform: Translate { x: 90 * (1 - show.value) + nudge.x; y: nudge.y }
        Accessible.role: Accessible.Dialog
        Accessible.name: qsTr("Notices")
        Panel { anchors.fill: parent }
        Words { id: title; Accessible.role: Accessible.Heading; x: 40; y: 40; text: qsTr("Notices"); color: "white"; size: Look.large; weight: Font.DemiBold }
        Item {
            id: port
            anchors { left: parent.left; right: parent.right; top: title.bottom; bottom: all.visible ? all.top : parent.bottom; leftMargin: 14; rightMargin: 14; topMargin: 24; bottomMargin: 20 }
            clip: true
            Repeater {
                id: each
                onItemAdded: Qt.callLater(news.arrange)
                model: cards
                Item {
                    id: card
                    required property int index
                    required property int id_
                    required property bool gone
                    readonly property var note: news.known[id_] ?? ({})
                    readonly property bool here: news.at === id_ && !gone
                    readonly property color ink: here ? Look.ink : Look.text
                    readonly property color soft: here ? Look.inkMute : Look.mute
                    property real high: -1
                    function stand(y: real): void { const first = high < 0 || news.fresh; high = y; if (first) { place.jump() } }
                    x: 14; y: place.value - slide.value
                    width: port.width - 28
                    height: words.height + 48
                    enabled: !gone
                    opacity: (1 - leaves.value) * Math.pow(Math.max(0, Math.min(1, (y + height) / height, (port.height - y) / height)), 1.5)
                    visible: opacity > 0
                    onHeightChanged: Qt.callLater(news.arrange)
                    onGoneChanged: Qt.callLater(news.arrange)
                    Accessible.role: Accessible.Button
                    Accessible.name: [note.from, note.title, note.text].filter(t => t).join(", ")
                    Accessible.focusable: true
                    Accessible.focused: here
                    Spring { id: place; target: card.high; response: Look.slow; calm: news.calm || !news.open }
                    Spring { id: leaves; target: card.gone ? 1 : 0; response: Look.quick; calm: news.calm }
                    Spring { id: focus_; target: card.here ? 1 : 0; calm: news.calm }
                    Spring { id: push; readonly property bool down: card.here && (news.held || press.down); target: down ? 1 : 0; response: down ? Look.press : Look.quick; calm: news.calm }
                    transform: Translate { x: 120 * leaves.value }
                    Item {
                        id: body
                        anchors.fill: parent
                        scale: 1 - 0.02 * push.value
                        Rectangle {
                            anchors { fill: parent; leftMargin: -6 * focus_.value; rightMargin: -6 * focus_.value; topMargin: -3 * focus_.value; bottomMargin: -3 * focus_.value }
                            radius: Look.tile
                            color: card.here ? "white" : "#14ffffff"
                            border { width: card.here ? 0 : 2; color: "#12ffffff" }
                            Behavior on color { ColorAnimation { duration: news.calm ? 0 : 110 } }
                        }
                        Rectangle {      // the ground of a sign. It stays dark on the white card, because many signs are light drawings
                            id: sign
                            x: 24; y: 24
                            width: 76; height: 76; radius: Look.key
                            color: card.here ? Look.raised : "#14ffffff"
                            Own { id: own; anchors.centerIn: parent; size: 48; icon: card.note.icon || null; other: "notifications" }
                            Line { visible: !own.there; anchors.centerIn: parent; name: "bell"; size: 38 }
                        }
                        Column {
                            id: words
                            anchors { left: sign.right; leftMargin: 24; right: parent.right; rightMargin: 24 }
                            y: 24
                            spacing: 4
                            Item {
                                width: parent.width; height: from.height
                                Words { id: from; inside: body.scale; width: Math.min(implicitWidth, parent.width - when.width - 24); text: card.note.from || qsTr("Notice"); textFormat: Text.PlainText; elide: Text.ElideRight; maximumLineCount: 1; color: card.soft; size: Look.small }
                                Words { id: when; inside: body.scale; anchors.right: parent.right; opacity: 1 - away.opacity; text: news.since(card.note.at ?? 0); color: card.soft; size: Look.small; even: true }
                            }
                            Words { inside: body.scale; visible: text !== ""; width: parent.width; text: card.note.title ?? ""; textFormat: Text.PlainText; wrapMode: Text.Wrap; elide: Text.ElideRight; maximumLineCount: 2; color: card.ink; size: Look.plain; weight: Font.DemiBold }
                            Words { inside: body.scale; visible: text !== ""; width: parent.width; text: card.note.text ?? ""; textFormat: Text.PlainText; wrapMode: Text.Wrap; elide: Text.ElideRight; maximumLineCount: 6; color: card.here ? Look.inkMute : Look.mute; size: Look.small }
                        }
                    }
                    Press { id: press; onPointed: news.point(card.id_); onClicked: news.act() }
                    Rectangle {          // for the mouse, in the place of the time. The controller has a button for it
                        id: away
                        visible: opacity > 0
                        opacity: card.here && news.pinned >= 0 ? 1 : 0
                        anchors { right: parent.right; top: parent.top; margins: 14 }
                        width: 52; height: 52; radius: Look.key
                        color: off.under ? Look.raised : "#1415181d"
                        Line { anchors.centerIn: parent; name: "x"; size: 32; color: off.under ? "white" : Look.ink }
                        Press { id: off; enabled: away.opacity > 0; onPointed: news.point(card.id_); onClicked: news.cross() }
                    }
                }
            }
        }
        Key { id: all; visible: news.many; anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: 26 } icon: "trash-2"; text: qsTr("Clear all"); here: news.at === -2; pressed: here && news.held; calm: news.calm; onPointed: news.point(-2); onClicked: news.act() }
    }
    // Where each card stands, and how far they are moved: as far as is needed to see all of the one that the controller is on
    function arrange(): void {
        let mine = null, y = 6;
        for (let i = 0; i < each.count; i++) { const c = each.itemAt(i); if (c && !c.gone) { c.stand(y); if (c.id_ === at) { mine = c } y += c.height + 12 } }
        const most = Math.max(0, y - 6 - port.height);
        if (pinned >= 0) { slide.target = Math.min(pinned, most) }
        else if (at === -2) { slide.target = most }
        else if (mine) { slide.target = Math.max(0, Math.min(most, mine.high - 6, Math.max(slide.target, mine.high + mine.height + 6 - port.height))) }
        if (fresh) { fresh = false; slide.jump() }
    }
    property bool fresh: false           // they were not there before, so nothing moves
    Spring { id: slide; response: Look.slow; calm: news.calm || !news.open }
    function refuse(): void { nudge.go(1, 0) }
    Nudge { id: nudge; calm: news.calm }
}
