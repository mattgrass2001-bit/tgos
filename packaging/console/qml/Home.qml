// The home screen: the games that were played last stand in the bar of the desktop, sized for a couch, and the one the controller is on fills the screen.
import QtQuick
import QtQuick.Effects

Item {
    id: home
    property var games: []
    property var apps: []                // [{name, image, about, page}] behind the games
    property bool ready: false           // false: the list is still being read
    property bool calm: false
    property string running              // id of the running game
    property bool there: false           // it has a window by now
    property string clock
    property string battery              // "78%", "" when no controller tells
    property int index: 0
    property bool held: false            // a button is down on the focused tile
    readonly property var row: games.slice(0, 7).concat(apps)
    readonly property var here: ready ? row[index] ?? null : null
    readonly property var game: here && !here.page ? here : null
    signal chosen(var entry)

    function move(x: int, y: int): bool {
        const next = index + x;
        if (!ready || !x || next < 0 || next >= row.length) { return nudge.go(x, y) }
        index = next;
        return true;
    }
    function act(): void { if (here) { chosen(here) } }
    onRowChanged: index = Math.max(0, Math.min(index, row.length - 1))

    property var told: null              // what the name on the screen says, and how much of it is there (Scene.qml)
    property real telling: 0
    property Item behind: null           // the picture, for the glass of the bar
    property real away: 0                // another page is there: the bar has gone down
    readonly property var pictured: game ?? games[Math.min(7, games.length) - 1] ?? null
    readonly property var hints: (here ? [{ button: "yes", text: here.page ? qsTr("Open") : here.id === running ? there ? qsTr("Keep playing") : qsTr("Keep waiting") : qsTr("Play") }] : []).concat(game ? [{ button: "more", text: qsTr("More") }] : [], [{ button: "start", text: qsTr("Menu") }])

    Text {                               // what there is to know about it, below its name
        x: 96
        anchors { bottom: parent.bottom; bottomMargin: 318 }
        opacity: home.telling
        text: !home.told ? "" : home.told.page ? home.told.about : home.facts(home.told)
        textFormat: Text.PlainText
        color: Look.text
        font.pixelSize: Look.plain
    }
    function facts(game): string { return [game.store, When.played(game.last), When.long(game.minutes)].filter(f => f).join(" · ") }

    Item {
        id: bar
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom; leftMargin: 96; rightMargin: 96; bottomMargin: 128 }
        height: 150
        transform: Translate { x: nudge.x; y: nudge.y + 70 * home.away }

        Rectangle { anchors { fill: parent; topMargin: 26 } radius: Look.big; color: "black"; opacity: 0.5; layer.enabled: true; layer.effect: MultiEffect { blurEnabled: true; blur: 1; blurMax: 64; autoPaddingEnabled: true } }
        ShaderEffectSource { id: under; sourceItem: home.behind; sourceRect: Qt.rect(bar.x, bar.y, bar.width, bar.height); anchors.fill: parent; visible: false; textureSize: Qt.size(bar.width / 4, bar.height / 4) }
        Rectangle { id: shape; anchors.fill: parent; radius: Look.big; visible: false; layer { enabled: true; smooth: true; textureSize: Look.dots(shape.width, shape.height) } }
        MultiEffect { anchors.fill: parent; source: under; autoPaddingEnabled: false; blurEnabled: true; blur: 1; blurMax: 48; saturation: 0.35; maskEnabled: true; maskSource: shape; maskThresholdMin: 0.5; maskSpreadAtMin: 1 }
        Rectangle { anchors.fill: parent; radius: Look.big; color: "#9e14181f"; border { width: 2; color: Look.edge } }

        Image { x: 48; anchors.verticalCenter: parent.verticalCenter; width: 56; height: 56; sourceSize: Look.dots(56, 56); source: "shield.svg" }
        Row {
            id: tiles
            anchors.centerIn: parent
            spacing: 16
            Repeater {
                model: home.ready ? home.row : 0
                Row {
                    id: place
                    required property var modelData
                    required property int index
                    spacing: 16
                    Item { visible: place.index === Math.min(7, home.games.length) && place.index > 0; width: 2; height: 96; Rectangle { anchors.verticalCenter: parent.verticalCenter; width: 2; height: 64; color: Look.edge } }
                    Tile {
                        name: place.modelData.name
                        image: place.modelData.image ?? (place.modelData.tall || place.modelData.wide || "")
                        here: home.index === place.index
                        pressed: here && home.held
                        running: home.running !== "" && place.modelData.id === home.running
                        calm: home.calm
                        MouseArea { anchors.fill: parent; hoverEnabled: true; onClicked: if (home.index === place.index) { home.act() } else { home.index = place.index } }
                    }
                }
            }
            Repeater {                   // the shapes of the tiles while the list is being read
                model: home.ready ? 0 : 7
                Rectangle {
                    id: bone
                    width: 96; height: 96; radius: Look.key; color: "white"; opacity: 0.1
                    SequentialAnimation on opacity { running: !home.calm; loops: Animation.Infinite; NumberAnimation { to: 0.05; duration: 700; easing.type: Easing.InOutSine } NumberAnimation { to: 0.1; duration: 700; easing.type: Easing.InOutSine } }
                }
            }
        }
        Row {
            anchors { right: parent.right; rightMargin: 34; verticalCenter: parent.verticalCenter }
            spacing: 24
            Text { visible: text !== ""; text: home.battery; color: Look.text; font { pixelSize: Look.plain; features: { "tnum": 1 } } }
            Text { text: home.clock; color: Look.text; font { pixelSize: Look.plain; features: { "tnum": 1 } } }
        }
    }
    function refuse(): void { nudge.go(1, 0) }
    Nudge { id: nudge; calm: home.calm }
}
