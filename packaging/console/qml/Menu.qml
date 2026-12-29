// The menu of the center button: over our own screens and, when a game runs, over the game. Nearly solid, so that it can be read over anything.
import QtQuick
import QtQuick.Effects

Item {
    id: menu
    property bool open: false
    property bool calm: false
    property bool held: false
    property string clock
    property string battery
    property int notes: 0                // notices that wait
    property int others: -1              // how many windows are open; -1: nobody knows
    property var game: null              // the running game
    property bool there: true            // and it has a window by now
    property int minutes: 0              // how long it has been running, -1: nobody saw it start
    property var sound: null
    property string row: "top"
    property int column: 0
    readonly property var blocks: game ? [{ text: game.tool ? qsTr("Go back") : there ? qsTr("Keep playing") : qsTr("Keep waiting"), icon: "play", what: "close" }, { text: qsTr("Home"), icon: "house", what: "home" }, { text: !there ? qsTr("Stop") : game.tool ? qsTr("Quit") : qsTr("Quit game"), icon: "x", what: "quit", button: "cross" }]
        : [{ text: qsTr("Home"), icon: "house", what: "home" }, { text: qsTr("Library"), icon: "layout-grid", what: "library" }, { text: qsTr("Desktop"), icon: "monitor", what: "desktop" }]
    readonly property var rows: ["top"].concat(sound?.there ? game && notes ? ["volume"] : ["volume", "output"] : [], notes ? ["notes"] : [], others < 0 ? [] : ["switch"], ["settings"], game ? ["desktop"] : [], ["power"])
    signal chosen(string what)

    function move(x: int, y: int): bool {
        const next = rows.indexOf(row) + y;
        if (y && next >= 0 && next < rows.length) { row = rows[next]; return true }
        if (x && row === "volume") { return sound.louder(0.05 * x) || nudge.go(x, 0) }
        if (x && row === "top" && column + x >= 0 && column + x < blocks.length) { column += x; return true }
        return nudge.go(x, y);
    }
    function act(): void {
        if (row === "top") { chosen(blocks[column].what) }
        else if (["notes", "switch", "settings", "desktop", "power"].includes(row)) { chosen(row) }
        else if (row === "output") { if (!sound.next()) { nudge.go(1, 0) } }
        else { nudge.go(1, 0) }
    }
    onOpenChanged: if (open) { row = "top"; column = 0 }
    onRowsChanged: if (!rows.includes(row)) { row = "top" }
    onGameChanged: { row = "top"; column = 0 }          // the blocks are others now, and nobody meant the one that has come under the finger

    visible: show.value > 0
    enabled: open
    Spring { id: show; target: menu.open ? 1 : 0; response: 0.3; calm: menu.calm }

    Rectangle {
        anchors.fill: parent
        opacity: show.value
        gradient: Gradient { orientation: Gradient.Horizontal; GradientStop { position: 0.4; color: "#33030509" } GradientStop { position: 1; color: "#b8030509" } }
        MouseArea { anchors.fill: parent; onClicked: menu.chosen("close") }
    }
    Item {
        id: panel
        anchors { right: parent.right; top: parent.top; bottom: parent.bottom; margins: 54 }
        width: 680
        opacity: show.value
        transform: Translate { x: 90 * (1 - show.value) + nudge.x; y: nudge.y }
        Accessible.role: Accessible.PopupMenu
        Accessible.name: qsTr("Menu")
        Rectangle { anchors { fill: parent; topMargin: 30 } radius: Look.big; color: "black"; opacity: 0.55; layer.enabled: true; layer.effect: MultiEffect { blurEnabled: true; blur: 1; blurMax: 64; autoPaddingEnabled: true } }
        Rectangle { anchors.fill: parent; radius: Look.big; color: Look.panel; border { width: 2; color: Look.edge } MouseArea { anchors.fill: parent } }

        Column {
            x: 26; y: 30
            width: parent.width - 52
            spacing: 14
            Item {
                width: parent.width; height: 124
                Plate { id: art; visible: !!menu.game; x: 10; width: 116; height: 116; radius: Look.key; image: menu.game ? menu.game.tall || menu.game.wide || "" : ""; word: menu.game ? menu.game.name.charAt(0) : ""; wordSize: 52 }
                Column {
                    anchors { left: menu.game ? art.right : parent.left; leftMargin: 24; right: time.left; rightMargin: 20; verticalCenter: art.verticalCenter }
                    spacing: 2
                    Text { width: parent.width; text: menu.game ? menu.game.name : qsTr("Menu"); textFormat: Text.PlainText; wrapMode: Text.Wrap; maximumLineCount: 2; elide: Text.ElideRight; lineHeight: 0.95; color: "white"; font { pixelSize: menu.game ? 35 : 44; weight: Font.DemiBold } }
                    Text { visible: !!menu.game; text: !menu.there ? qsTr("Starting…") : menu.game?.tool || menu.minutes < 0 ? qsTr("Running") : When.playing(menu.minutes); color: Look.mute; font.pixelSize: 28 }
                }
                Column {
                    id: time
                    anchors { right: parent.right; rightMargin: 14; verticalCenter: art.verticalCenter }
                    spacing: 2
                    Text { anchors.right: parent.right; text: menu.clock; color: Look.text; font { pixelSize: 32; features: { "tnum": 1 } } }
                    Row {                // the controller's battery
                        visible: menu.battery !== ""
                        anchors.right: parent.right
                        spacing: 10
                        Accessible.name: qsTr("Controller") + " " + menu.battery
                        Line { anchors.verticalCenter: parent.verticalCenter; name: "gamepad-2"; size: 30; color: Look.mute }
                        Text { text: menu.battery; color: Look.mute; font { pixelSize: 28; features: { "tnum": 1 } } }
                    }
                }
            }
            Row {
                spacing: 12
                Repeater {
                    model: menu.blocks
                    Key {
                        required property var modelData
                        required property int index
                        tall: true
                        width: menu.game ? (index ? 186 : 232) : 201
                        text: modelData.text; icon: modelData.icon; button: modelData.button ?? ""
                        here: menu.row === "top" && menu.column === index
                        pressed: here && menu.held
                        calm: menu.calm
                        onClicked: { menu.row = "top"; menu.column = index; menu.act() }
                    }
                }
            }
            Key { visible: !!menu.sound?.there; width: parent.width; icon: menu.sound?.muted ? "volume-x" : "volume-2"; text: qsTr("Volume"); level: menu.sound?.level ?? 0; here: menu.row === "volume"; pressed: here && menu.held; calm: menu.calm; onClicked: menu.row = "volume" }
            Key { visible: menu.rows.includes("output"); width: parent.width; icon: "headphones"; text: qsTr("Play sound on"); about: menu.sound?.output ?? ""; here: menu.row === "output"; pressed: here && menu.held; calm: menu.calm; onClicked: { menu.row = "output"; menu.act() } }
            Key { visible: menu.notes > 0; width: parent.width; icon: "bell"; text: qsTr("Notices"); value: menu.notes; here: menu.row === "notes"; pressed: here && menu.held; calm: menu.calm; onClicked: { menu.row = "notes"; menu.act() } }
            Key { visible: menu.others >= 0; width: parent.width; icon: "gallery-horizontal"; text: qsTr("What’s open"); value: menu.others || ""; here: menu.row === "switch"; pressed: here && menu.held; calm: menu.calm; onClicked: { menu.row = "switch"; menu.act() } }
            Key { width: parent.width; icon: "sliders-horizontal"; text: qsTr("Settings"); here: menu.row === "settings"; pressed: here && menu.held; calm: menu.calm; onClicked: { menu.row = "settings"; menu.act() } }
            Key { visible: !!menu.game; width: parent.width; icon: "monitor"; text: qsTr("Desktop"); here: menu.row === "desktop"; pressed: here && menu.held; calm: menu.calm; onClicked: { menu.row = "desktop"; menu.act() } }
        }
        Key { anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: 26 } icon: "power"; text: qsTr("Power"); here: menu.row === "power"; pressed: here && menu.held; calm: menu.calm; onClicked: { menu.row = "power"; menu.act() } }
    }
    function refuse(): void { nudge.go(1, 0) }
    Nudge { id: nudge; calm: menu.calm }
}
