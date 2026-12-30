// Everything that is open, side by side, to go from one to another: by holding the center button, or from the menu. What was used last stands first; Home and Desktop stand at the end.
import QtQuick

Item {
    id: switcher
    property bool open: false
    property bool calm: false
    property bool held: false
    property string clock
    property var cards: []               // what is open now: [{key, name, below, image, icon, game}], the last used one first
    property bool glass: false           // another program shows behind it
    readonly property real shown: show.value
    property bool came: false            // from the first of them. Then the controller stands on the second: that is where most want to go
    property var known: ({})             // key → card, also of one that has just closed
    property var closing: ({})           // key → it was asked to close
    property var stuck: ({})             // key → it was asked to, and is still there
    property var places: ({})            // key → where it stands
    property int index: 0                // of the row in `keys`
    property real wide: 0
    readonly property string key: index >= 0 && index < keys.count ? keys.get(index).key : ""
    readonly property var card: known[key] ?? null
    readonly property bool window: key !== "home" && key !== "desktop" && !!card && !card.tray
    readonly property var fixed: [{ key: "home", name: qsTr("Home"), drawing: "house" }, { key: "desktop", name: qsTr("Desktop"), drawing: "monitor" }]
    readonly property var hints: [{ button: "yes", text: qsTr("Open") }].concat(window ? [{ button: "cross", text: qsTr("Close") }] : [], [{ button: "no", text: qsTr("Back") }])
    signal chosen(string key)
    signal shut(string key)

    function move(x: int, y: int): bool {
        const next = x ? near(index + x, x) : -1;
        if (next < 0) { return nudge.go(x, y) }
        pinned = NaN;
        index = next;
        return true;
    }
    property real pinned: NaN            // the mouse is on the cards. Then they stay where they are, and no other one comes under the arrow by itself
    readonly property bool flat: true    // they stand side by side, for the wheel
    function point(i: int): void { if (!keys.get(i).gone) { if (isNaN(pinned)) { pinned = slide.target } index = i } }
    function act(): void { if (closing[key]) { nudge.go(0, 1) } else { chosen(key) } }
    function close(): void { if (window && !closing[key]) { shut(key) } else { nudge.go(1, 0) } }
    function waits(key: string): void { closing = Object.assign({}, closing, { [key]: true }); stuck = {} }
    function near(at: int, way: int): int { while (at >= 0 && at < keys.count && keys.get(at).gone) { at += way } return at >= 0 && at < keys.count ? at : -1 }

    onOpenChanged: if (open) { fill() }
    onCardsChanged: if (open) { follow() }
    function fill(): void {
        const was = key, all = cards.concat(fixed);
        keys.clear();
        pinned = NaN;
        known = all.reduce((to, c) => { to[c.key] = c; return to }, {});
        places = all.reduce((to, c, i) => { to[c.key] = i ? to[all[i - 1].key] + size(all[i - 1].key) + 44 : 0; return to }, {});       // each stands there from its first picture on
        for (const c of all) { keys.append({ key: c.key, gone: false }) }
        const back_ = resume, at = back_ ? all.findIndex(c => c.key === was) : -1;
        index = at >= 0 ? at : came && cards.length ? 1 : 0;
        resume = false;
        if (!back_) { closing = {}; stuck = {} }
        arrange();
        slide.jump();
    }
    property bool resume: false          // the way leads back here from a question, to the card that it was about
    property bool fromMenu: false        // and from here to the menu
    function start(menu: bool): void { resume = false; fromMenu = menu }
    // A window opens or closes meanwhile: nothing moves under the controller but the gap that closes
    function follow(): void {
        const now = cards.concat(fixed), at = key, all = Object.assign({}, known);
        for (const c of now) { all[c.key] = c }
        known = all;
        for (let i = 0; i < keys.count; i++) { if (!keys.get(i).gone && !now.some(c => c.key === keys.get(i).key)) { keys.setProperty(i, "gone", true); sweep.restart() } }
        for (const c of cards) {
            let i = 0;
            while (i < keys.count && keys.get(i).key !== c.key) { i++ }
            if (i < keys.count) { keys.setProperty(i, "gone", false) } else { keys.insert(keys.count - 2, { key: c.key, gone: false }); if (index >= keys.count - 3) { index = find(at) } }
        }
        if (keys.get(index).gone) { index = near(index, 1) }                  // Home is always there
        arrange();
    }
    function find(what: string): int { for (let i = 0; i < keys.count; i++) { if (keys.get(i).key === what) { return i } } return 0 }
    function arrange(): void {
        const to = {};
        let x = 0;
        for (let i = 0; i < keys.count; i++) { const one = keys.get(i); to[one.key] = x; if (!one.gone) { x += size(one.key) + 44 } }
        wide = x - 44;
        places = to;
    }
    function size(key: string): int { return key === "home" || key === "desktop" ? 270 : 480 }
    Timer { id: sweep; interval: 400; onTriggered: { for (let i = keys.count - 1; i >= 0; i--) { if (keys.get(i).gone) { keys.remove(i); if (i < switcher.index) { switcher.index-- } } } switcher.arrange() } }
    Timer {
        interval: 5000
        running: switcher.open && Object.keys(switcher.closing).length > 0
        onTriggered: { switcher.stuck = switcher.closing; switcher.closing = {} }
    }
    ListModel { id: keys }

    visible: show.value > 0
    enabled: open
    Spring { id: show; target: switcher.open ? 1 : 0; response: Look.slow; calm: switcher.calm }

    Rectangle {                          // a program with a page of text must not run into the names, and it still shows that it's there
        id: dark
        readonly property color ends: switcher.glass ? "#ea060810" : "#07090d"
        readonly property color middle: switcher.glass ? "#f6060810" : "#07090d"
        anchors.fill: parent
        opacity: show.value
        gradient: Gradient { GradientStop { position: 0; color: dark.ends } GradientStop { position: 0.32; color: dark.middle } GradientStop { position: 0.72; color: dark.middle } GradientStop { position: 1; color: dark.ends } }
        MouseArea { anchors.fill: parent }
    }
    Item {
        anchors.fill: parent
        opacity: show.value
        Words { x: 96; y: 60; text: switcher.cards.length ? qsTr("Open now") : qsTr("Nothing else is open"); color: "white"; size: Look.title; weight: Font.DemiBold }
        Words { anchors { right: parent.right; rightMargin: 96 } y: 76; text: switcher.clock; color: Look.text; size: Look.plain; even: true }
        Item {
            id: strip
            y: 360 + 40 * (1 - show.value)
            x: slide.value + nudge.x
            transform: Translate { y: nudge.y }
            Spring { id: slide; calm: switcher.calm; response: Look.slow; target: switcher.wide <= 1728 ? (1920 - switcher.wide) / 2 : !isNaN(switcher.pinned) ? Math.max(1824 - switcher.wide, switcher.pinned) : Math.max(1824 - switcher.wide, Math.min(96, 960 - (switcher.places[switcher.key] ?? 0) - switcher.size(switcher.key) / 2)) }
            Repeater {
                model: keys
                Card {
                    id: one
                    required property string key
                    required property int index
                    required property bool gone
                    readonly property var its: switcher.known[key] ?? ({})
                    width: switcher.size(key)
                    x: to.value
                    name: its.name ?? ""
                    below: switcher.stuck[key] ? qsTr("Still open. It may be asking something.") : its.below ?? ""
                    image: its.image ?? ""
                    icon: its.icon ?? null
                    drawing: its.drawing ?? ""
                    closing: !!switcher.closing[key]
                    here: switcher.index === index
                    pressed: here && switcher.held
                    calm: switcher.calm
                    opacity: there.value
                    y: 30 * (1 - there.value)
                    visible: opacity > 0.01
                    onPointed: switcher.point(index)
                    onClicked: switcher.act()
                    Spring { id: to; target: switcher.places[one.key] ?? 0; calm: switcher.calm; response: Look.slow; Component.onCompleted: jump() }
                    Spring { id: there; target: one.gone ? 0 : 1; calm: switcher.calm; Component.onCompleted: jump() }
                }
            }
        }
    }
    function refuse(): void { nudge.go(1, 0) }
    Nudge { id: nudge; calm: switcher.calm }
}
