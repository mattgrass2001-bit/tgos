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
    readonly property int across: 7
    readonly property var stores: [""].concat([...new Set(games.map(g => g.store))].sort((a, b) => games.filter(g => g.store === b).length - games.filter(g => g.store === a).length || a.localeCompare(b)))
    readonly property var row: store === "" ? games : games.filter(g => g.store === store)
    readonly property var game: index >= 0 && index < row.length ? row[index] : null
    property int column: 0               // where the controller goes back to after a short last row
    signal chosen(var entry)

    function wall(x: int, y: int): bool { bump.x = x; bump.y = y; bump.restart(); return false }
    function move(x: int, y: int): bool {
        if (!ready) { return wall(x, y) }
        if (index < 0) {
            if (y > 0 && row.length) { index = Math.min(column, row.length - 1); return true }
            const next = stores.indexOf(store) + x;
            if (y || next < 0 || next >= stores.length) { return wall(x, y) }
            store = stores[next];
            return true;
        }
        if (x) {
            const to = index + x;
            if (to < 0 || to >= row.length || Math.floor(to / across) !== Math.floor(index / across)) { return wall(x, 0) }
            index = to;
            column = to % across;
            return true;
        }
        const line = Math.floor(index / across) + y;
        if (line < 0) { index = -1; return true }
        if (line > Math.floor((row.length - 1) / across)) { return wall(0, y) }
        index = Math.min(line * across + column, row.length - 1);
        return true;
    }
    function find(id: string): void { store = ""; index = Math.max(0, games.findIndex(g => g.id === id)); column = index % across; slide.jump() }
    onRowChanged: { if (index >= row.length) { index = row.length - 1 } if (index < 0) { column = 0; slide.jump() } }
    onReadyChanged: if (ready && row.length) { index = 0 }
    onStoresChanged: if (!stores.includes(store)) { store = "" }

    Rectangle { anchors.fill: parent; gradient: Gradient { GradientStop { position: 0; color: "#10141c" } GradientStop { position: 1; color: "#07090d" } } }

    Item {
        id: port
        anchors { fill: parent; topMargin: 152 }
        clip: true
        transform: Translate { x: bump.value * bump.x; y: bump.value * bump.y }
        Spring { id: slide; calm: library.calm; response: 0.34; target: -Math.max(0, Math.min(Math.floor(Math.max(0, library.index) / library.across) * sheet.cellHeight, sheet.contentHeight - port.height + 40)) }
        GridView {
            id: sheet
            x: 96
            width: library.across * cellWidth
            height: port.height
            cellWidth: 251
            cellHeight: 426
            topMargin: 32
            interactive: false
            cacheBuffer: 426
            contentY: -32 - slide.value
            model: library.ready ? library.row.length : 0
            delegate: Cover {
                required property int index
                readonly property var game: library.row[index] ?? ({})
                width: 221
                height: 394
                name: game.name ?? ""
                image: game.tall || game.wide || ""
                below: game.store ?? ""
                here: library.index === index
                pressed: here && library.held
                calm: library.calm
                MouseArea { anchors.fill: parent; onClicked: library.index === parent.index ? library.chosen(parent.game) : (library.index = parent.index, library.column = parent.index % library.across) }
            }
        }
        Grid {                           // the shapes of the covers while the list is being read
            x: 96; y: 32
            visible: !library.ready
            columns: library.across
            columnSpacing: 30; rowSpacing: 131
            Repeater {
                model: 14
                Rectangle {
                    width: 221; height: 295; radius: 26; color: "white"; opacity: 0.09
                    SequentialAnimation on opacity { running: !library.calm && !library.ready; loops: Animation.Infinite; NumberAnimation { to: 0.045; duration: 700; easing.type: Easing.InOutSine } NumberAnimation { to: 0.09; duration: 700; easing.type: Easing.InOutSine } }
                }
            }
        }
        Column {
            anchors.centerIn: parent
            visible: library.ready && library.games.length === 0
            spacing: 14
            Text { anchors.horizontalCenter: parent.horizontalCenter; text: library.unread ? qsTr("Your games couldn’t be read") : qsTr("No games yet"); color: "white"; font { pixelSize: 44; weight: Font.DemiBold } }
            Text { anchors.horizontalCenter: parent.horizontalCenter; text: library.unread ? qsTr("Open the library again in a moment.") : qsTr("Games you install show up here."); color: "#dbf0f2f5"; font.pixelSize: 32 }
        }
    }

    Row {
        x: 96; y: 60
        spacing: 12
        Text { anchors.verticalCenter: parent.verticalCenter; text: qsTr("Library"); color: "white"; rightPadding: 28; font { pixelSize: 56; weight: Font.Bold; letterSpacing: -1 } }
        Repeater {
            model: library.ready && library.stores.length > 2 ? library.stores : []
            Rectangle {
                id: tab
                required property string modelData
                readonly property bool on: library.store === modelData
                readonly property bool here: on && library.index < 0
                anchors.verticalCenter: parent.verticalCenter
                width: label.implicitWidth + 48; height: 64; radius: 18
                color: here ? "white" : on ? "#2effffff" : "transparent"
                Behavior on color { ColorAnimation { duration: library.calm ? 0 : 120 } }
                Accessible.role: Accessible.PageTab
                Accessible.name: label.text
                Text { id: label; anchors.centerIn: parent; text: tab.modelData || qsTr("All"); textFormat: Text.PlainText; color: tab.here ? "#0b0e13" : "#f0f2f5"; font { pixelSize: 30; weight: Font.Medium } }
                MouseArea { anchors.fill: parent; onClicked: { library.store = tab.modelData; library.index = -1 } }
            }
        }
    }
    Text { anchors { right: parent.right; rightMargin: 96 } y: 76; text: library.clock; color: "#f0f2f5"; font { pixelSize: 30; weight: Font.Medium; features: { "tnum": 1 } } }

    SequentialAnimation {
        id: bump
        property int x: 0
        property int y: 0
        property real value: 0
        NumberAnimation { target: bump; property: "value"; to: -9; duration: 70; easing.type: Easing.OutQuad }
        NumberAnimation { target: bump; property: "value"; to: 0; duration: 180; easing.type: Easing.OutCubic }
    }
}
