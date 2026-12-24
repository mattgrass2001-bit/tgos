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
    property string clock
    property string battery              // "78%", "" when no controller tells
    property int index: 0
    property bool held: false            // a button is down on the focused tile
    readonly property var row: games.slice(0, 7).concat(apps)
    readonly property var here: ready ? row[index] ?? null : null
    readonly property var game: here && !here.page ? here : null
    signal chosen(var entry)

    function move(by: int): bool {
        const next = index + by;
        if (!ready || next < 0 || next >= row.length) { bump.by = by; bump.restart(); return false }
        index = next;
        return true;
    }
    onRowChanged: index = Math.max(0, Math.min(index, row.length - 1))

    Backdrop { id: back; anchors.fill: parent; calm: home.calm; image: whose ? whose.hero || whose.wide || "" : ""; readonly property var whose: home.game ?? home.games[Math.min(7, home.games.length) - 1] ?? null }
    Rectangle {
        anchors.fill: parent
        gradient: Gradient { GradientStop { position: 0.42; color: "#0004060a" } GradientStop { position: 0.7; color: "#6b04060a" } GradientStop { position: 1; color: "#d904060a" } }
    }
    Rectangle {
        anchors.fill: parent
        gradient: Gradient { orientation: Gradient.Horizontal; GradientStop { position: 0; color: "#a604060a" } GradientStop { position: 0.52; color: "#0004060a" } }
    }

    // the name of the game, what there is to know about it, and what the buttons do
    Column {
        id: words
        property var shown: null
        x: 96
        anchors { bottom: parent.bottom; bottomMargin: 252 }
        width: 1100
        spacing: 26
        opacity: home.here && shown === home.here ? 1 : 0
        Behavior on opacity { enabled: words.opacity < 1; NumberAnimation { duration: home.calm ? 0 : 200 } }
        Connections {
            target: home
            function onHereChanged(): void { swap.restart() }
        }
        Timer { id: swap; interval: 70; running: true; onTriggered: words.shown = home.here }
        Image {
            id: logo
            visible: status === Image.Ready
            source: words.shown?.logo ?? ""
            width: Math.min(760, implicitWidth); height: Math.min(260, implicitHeight)
            fillMode: Image.PreserveAspectFit
            horizontalAlignment: Image.AlignLeft
            asynchronous: true
        }
        Text {
            visible: !logo.visible
            width: parent.width
            text: words.shown ? words.shown.name : ""
            textFormat: Text.PlainText
            wrapMode: Text.Wrap
            maximumLineCount: 2
            elide: Text.ElideRight
            lineHeight: 0.95
            color: "white"
            font { pixelSize: 112; weight: Font.Bold; letterSpacing: -3 }
        }
        Text {
            text: !words.shown ? "" : words.shown.page ? words.shown.about : home.facts(words.shown)
            textFormat: Text.PlainText
            color: "#dbf0f2f5"
            font.pixelSize: 32
        }
        Row {
            spacing: 44
            Hint { letter: "A"; text: words.shown?.page ? qsTr("Open") : words.shown && words.shown.id === home.running ? qsTr("Keep playing") : qsTr("Play") }
            Hint { visible: !words.shown?.page; letter: "Y"; text: qsTr("More") }
        }
    }
    function facts(game): string {
        const days = Math.floor((new Date().setHours(0, 0, 0, 0) - new Date(game.last * 1000).setHours(0, 0, 0, 0)) / 864e5 + 0.5);
        const last = !game.last ? qsTr("Not played yet") : days <= 0 ? qsTr("Played today") : days === 1 ? qsTr("Played yesterday")
            : days < 7 ? qsTr("Played %1").arg(new Date(game.last * 1000).toLocaleDateString(Qt.locale(), "dddd"))
            : qsTr("Played %1").arg(new Date(game.last * 1000).toLocaleDateString(Qt.locale(), Locale.ShortFormat));
        const hours = Math.round(game.minutes / 60);
        return [game.store, last].concat(game.minutes < 1 ? [] : hours < 1 ? [game.minutes === 1 ? qsTr("1 minute") : qsTr("%1 minutes").arg(game.minutes)] : [hours === 1 ? qsTr("1 hour") : qsTr("%1 hours").arg(hours)]).join(" · ");
    }

    Item {
        id: bar
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom; leftMargin: 96; rightMargin: 96; bottomMargin: 54 }
        height: 150
        transform: Translate { x: bump.value }

        Rectangle { anchors { fill: parent; topMargin: 26 } radius: 44; color: "black"; opacity: 0.5; layer.enabled: true; layer.effect: MultiEffect { blurEnabled: true; blur: 1; blurMax: 64; autoPaddingEnabled: true } }
        ShaderEffectSource { id: under; sourceItem: back; sourceRect: Qt.rect(bar.x, bar.y, bar.width, bar.height); anchors.fill: parent; visible: false; textureSize: Qt.size(bar.width / 4, bar.height / 4) }
        Rectangle { id: shape; anchors.fill: parent; radius: 44; visible: false; layer.enabled: true }
        MultiEffect { anchors.fill: parent; source: under; autoPaddingEnabled: false; blurEnabled: true; blur: 1; blurMax: 48; saturation: 0.35; maskEnabled: true; maskSource: shape; maskThresholdMin: 0.5; maskSpreadAtMin: 1 }
        Rectangle { anchors.fill: parent; radius: 44; color: "#9e14181f"; border { width: 1.5; color: "#24ffffff" } }

        Image { x: 48; anchors.verticalCenter: parent.verticalCenter; width: 56; height: 56; sourceSize: Qt.size(112, 112); source: "shield.svg" }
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
                    Item { visible: place.index === Math.min(7, home.games.length) && place.index > 0; width: 2; height: 96; Rectangle { anchors.verticalCenter: parent.verticalCenter; width: 2; height: 64; color: "#24ffffff" } }
                    Tile {
                        name: place.modelData.name
                        image: place.modelData.image ?? (place.modelData.tall || place.modelData.wide || "")
                        here: home.index === place.index
                        pressed: here && home.held
                        running: home.running !== "" && place.modelData.id === home.running
                        calm: home.calm
                        MouseArea { anchors.fill: parent; hoverEnabled: true; onClicked: home.index === place.index ? home.chosen(place.modelData) : home.index = place.index }
                    }
                }
            }
            Repeater {                   // the shapes of the tiles while the list is being read
                model: home.ready ? 0 : 7
                Rectangle {
                    id: bone
                    width: 96; height: 96; radius: 24; color: "white"; opacity: 0.1
                    SequentialAnimation on opacity { running: !home.calm; loops: Animation.Infinite; NumberAnimation { to: 0.05; duration: 700; easing.type: Easing.InOutSine } NumberAnimation { to: 0.1; duration: 700; easing.type: Easing.InOutSine } }
                }
            }
        }
        Row {
            anchors { right: parent.right; rightMargin: 34; verticalCenter: parent.verticalCenter }
            spacing: 24
            Text { visible: text !== ""; text: home.battery; color: "#f0f2f5"; font { pixelSize: 30; weight: Font.Medium; features: { "tnum": 1 } } }
            Text { text: home.clock; color: "#f0f2f5"; font { pixelSize: 30; weight: Font.Medium; features: { "tnum": 1 } } }
        }
    }
    SequentialAnimation {                // the end of the row: the press was seen, there is nothing further
        id: bump
        property real by: 0
        property real value: 0
        NumberAnimation { target: bump; property: "value"; to: -9 * bump.by; duration: 70; easing.type: Easing.OutQuad }
        NumberAnimation { target: bump; property: "value"; to: 0; duration: 180; easing.type: Easing.OutCubic }
    }
}
