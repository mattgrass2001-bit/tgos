// Every installed game, one page for all stores. Only the rows on the screen exist, so a thousand games cost what thirty do.
import QtQuick

Item {
    id: library
    property var games: []
    property bool ready: false
    property bool unread: false          // a launcher's list could not be read, so "No games" would be a guess
    property bool calm: false
    property bool held: false
    property string clock
    property string store                // "": all of them
    property int index: 0                // -1: the controller is on the stores
    property string at                   // the id of the chosen game: it stays the chosen one when others come and go
    property bool used: false            // somebody has chosen here. Until then it is the first one, whichever that is
    property bool going: false           // a press moves the controller to another game. Only then the covers slide: when others come and go, the game stays where it is on the screen
    readonly property int across: 7
    readonly property var stores: [""].concat([...new Set(games.map(g => g.store))].sort((a, b) => games.filter(g => g.store === b).length - games.filter(g => g.store === a).length || a.localeCompare(b)))
    readonly property var row: store === "" ? games : games.filter(g => g.store === store)
    readonly property var game: index >= 0 && index < row.length ? row[index] : null
    readonly property bool shops: ready && stores.length > 2      // with one store there is nothing to choose
    property int column: 0               // where the controller goes back to after a short last row
    readonly property var hints: (game ? [{ button: "yes", text: qsTr("Open") }] : []).concat([{ button: "no", text: qsTr("Back") }])
    signal chosen(var entry)

    function go(to: int): void { used = going = true; index = to; going = false }
    function move(x: int, y: int): bool {
        if (!ready) { return nudge.go(x, y) }
        if (index < 0) {
            if (y > 0 && row.length) { go(Math.min(column, row.length - 1)); return true }
            const next = stores.indexOf(store) + x;
            if (y || next < 0 || next >= stores.length) { return nudge.go(x, y) }
            store = stores[next];
            return true;
        }
        if (x) {
            const to = index + x;
            if (to < 0 || to >= row.length || Math.floor(to / across) !== Math.floor(index / across)) { return nudge.go(x, 0) }
            go(to);
            column = to % across;
            return true;
        }
        const line = Math.floor(index / across) + y;
        if (line < 0) { if (!shops) { return nudge.go(0, y) } go(-1); return true }
        if (line > Math.floor((row.length - 1) / across)) { return nudge.go(0, y) }
        go(Math.min(line * across + column, row.length - 1));
        return true;
    }
    function act(): void { if (game) { used = true; chosen(game) } else { nudge.go(0, 1) } }
    function keep(): void {
        const to = index >= 0 && at && (used || visible) ? row.findIndex(g => g.id === at) : -1;
        if (to >= 0 && to !== index) { index = to; column = to % across }
        else if (index >= row.length) { index = row.length - 1 }
        else if (index > 0 && !used && !visible) { index = column = 0 }
        if (index < 0) { column = 0 }
        settle();
        at = row[index]?.id ?? "";
    }
    onIndexChanged: at = row[index]?.id ?? ""
    onRowChanged: keep()
    onReadyChanged: settle()
    onShopsChanged: settle()
    function settle(): void { if (index < 0 && !shops && row.length) { index = 0 } }
    onStoresChanged: if (!stores.includes(store)) { store = "" }

    Rectangle { anchors.fill: parent; gradient: Gradient { GradientStop { position: 0; color: "#10141c" } GradientStop { position: 1; color: "#07090d" } } }

    Item {
        id: port
        anchors { fill: parent; topMargin: 152; bottomMargin: 128 }
        clip: true
        transform: Translate { x: nudge.x; y: nudge.y }
        Spring { id: slide; calm: library.calm || !library.going && !slide.running; response: Look.slow; target: -Math.max(0, Math.min(Math.floor(Math.max(0, library.index) / library.across) * sheet.cellHeight, Math.ceil(sheet.count / library.across) * sheet.cellHeight - 2 * sheet.cellHeight)) }
        GridView {
            id: sheet
            x: 96
            width: library.across * cellWidth
            height: port.height
            cellWidth: 253
            cellHeight: 396               // two rows, and the words of the second end where the line of the buttons begins
            topMargin: 30
            interactive: false
            cacheBuffer: 396
            contentY: { model; return -30 - slide.value }       // with another number of games it goes to its top by itself
            model: library.ready ? library.row.length : 0
            delegate: Cover {
                required property int index
                readonly property var game: library.row[index] ?? ({})
                width: 209
                height: 378
                name: game.name ?? ""
                image: game.tall || game.wide || ""
                below: game.store ?? ""
                here: library.index === index
                pressed: here && library.held
                calm: library.calm
                MouseArea { anchors.fill: parent; onClicked: if (library.index === parent.index) { library.act() } else { library.go(parent.index); library.column = parent.index % library.across } }
            }
        }
        Rectangle { visible: sheet.count > 2 * library.across; readonly property real ends: Math.ceil(sheet.count / library.across) * sheet.cellHeight; readonly property real long: (port.height - 40) * port.height / ends; x: 1852; y: 20 + (port.height - 40 - height) * Math.max(0, Math.min(1, -slide.value / (ends - 2 * sheet.cellHeight))); width: 4; height: long; radius: 2; color: Look.mute; opacity: 0.5 }          // how much more there is, as in a list
        Grid {                           // the shapes of the covers while the list is being read
            x: 96; y: 30
            visible: !library.ready
            columns: library.across
            columnSpacing: 44; rowSpacing: 117
            Repeater {
                model: 14
                Rectangle {
                    width: 209; height: 279; radius: Look.tile; color: "white"; opacity: 0.09
                    SequentialAnimation on opacity { running: !library.calm && !library.ready; loops: Animation.Infinite; NumberAnimation { to: 0.045; duration: 700; easing.type: Easing.InOutSine } NumberAnimation { to: 0.09; duration: 700; easing.type: Easing.InOutSine } }
                }
            }
        }
        Column {
            anchors.centerIn: parent
            visible: library.ready && library.games.length === 0
            spacing: 14
            Text { anchors.horizontalCenter: parent.horizontalCenter; text: library.unread ? qsTr("Your games couldn’t be read") : qsTr("No games yet"); color: "white"; font { pixelSize: Look.large; weight: Font.DemiBold } }
            Text { anchors.horizontalCenter: parent.horizontalCenter; text: library.unread ? qsTr("Trying again…") : qsTr("Games you install show up here."); color: Look.text; font.pixelSize: Look.plain }
        }
    }

    Row {
        id: head
        x: 96; y: 60
        spacing: 12
        Text { anchors.verticalCenter: parent.verticalCenter; text: qsTr("Library"); color: "white"; rightPadding: 28; font { pixelSize: Look.title; weight: Font.DemiBold } }
        Repeater {
            model: library.shops ? library.stores : []
            Rectangle {
                id: tab
                required property string modelData
                readonly property bool on: library.store === modelData
                readonly property bool here: on && library.index < 0
                anchors.verticalCenter: parent.verticalCenter
                width: label.implicitWidth + 48; height: 64; radius: Look.key
                color: here ? "white" : on ? "#2effffff" : "transparent"
                Behavior on color { ColorAnimation { duration: library.calm ? 0 : 120 } }
                Accessible.role: Accessible.PageTab
                Accessible.name: label.text
                Accessible.focusable: true
                Accessible.focused: tab.here
                Text { id: label; anchors.centerIn: parent; text: tab.modelData || qsTr("All"); textFormat: Text.PlainText; color: tab.here ? Look.ink : Look.text; font { pixelSize: Look.plain } }
                MouseArea { anchors.fill: parent; onClicked: { library.store = tab.modelData; library.index = -1 } }
            }
        }
    }
    Text { visible: head.x + head.width + 30 < x; anchors { right: parent.right; rightMargin: 96 } y: 76; text: library.clock; color: Look.text; font { pixelSize: Look.plain; features: { "tnum": 1 } } }

    function refuse(): void { nudge.go(1, 0) }
    Nudge { id: nudge; calm: library.calm }
}
