// One game: its picture, the button that starts it, and what there is to know about it.
import QtQuick

Item {
    id: page
    property var game: null
    property bool calm: false
    property bool held: false
    property bool running: false
    property bool there: false           // and it has a window by now
    property string clock
    readonly property var facts: !game ? [] : [
        { name: qsTr("Last played"), value: When.last(game.last) },
        { name: qsTr("Play time"), value: When.long(game.minutes) || "–" },
        { name: qsTr("Size"), value: When.size(game.size) },
        { name: qsTr("From"), value: game.store }].filter(f => f.value)
    signal chosen(var entry)

    function move(x: int, y: int): bool { return nudge.go(x, y) }
    function act(): void { if (game) { chosen(game) } }

    Rectangle { anchors.fill: parent; color: "#07090d" }
    Backdrop { anchors.fill: parent; calm: page.calm; now: true; image: page.game ? page.game.hero || page.game.wide || "" : "" }
    Rectangle {
        anchors.fill: parent
        gradient: Gradient { GradientStop { position: 0.35; color: "#0004060a" } GradientStop { position: 0.7; color: "#8004060a" } GradientStop { position: 1; color: "#e604060a" } }
    }
    Rectangle {
        anchors.fill: parent
        gradient: Gradient { orientation: Gradient.Horizontal; GradientStop { position: 0; color: "#a604060a" } GradientStop { position: 0.6; color: "#0004060a" } }
    }
    Column {
        anchors { left: parent.left; bottom: parent.bottom; leftMargin: 96; bottomMargin: 84 }
        spacing: 36
        transform: Translate { x: nudge.x; y: nudge.y }
        Name { game: page.game; width: 1500 }
        Key { icon: "play"; text: page.running ? page.there ? qsTr("Keep playing") : qsTr("Keep waiting") : qsTr("Play"); here: true; pressed: page.held; calm: page.calm; onClicked: page.act() }
        Rectangle {
            width: strip.width; height: strip.height
            radius: Look.tile
            color: "#d914181f"
            border { width: 2; color: Look.edge }
            Row {
                id: strip
                Repeater {
                    model: page.facts
                    Item {
                        id: fact
                        required property var modelData
                        required property int index
                        width: pair.width + 80; height: pair.height + 48
                        Rectangle { visible: fact.index > 0; anchors.verticalCenter: parent.verticalCenter; width: 1.5; height: parent.height - 3; color: "#1affffff" }
                        Column {
                            id: pair
                            x: 40; y: 24
                            spacing: 4
                            Text { text: fact.modelData.name; color: Look.mute; font.pixelSize: 28 }
                            Text { text: fact.modelData.value; textFormat: Text.PlainText; color: Look.text; font { pixelSize: 32; weight: Font.DemiBold } }
                        }
                    }
                }
            }
        }
    }
    Text { anchors { right: parent.right; rightMargin: 96 } y: 76; text: page.clock; color: Look.text; font { pixelSize: 30; features: { "tnum": 1 } } }
    Hint { anchors { right: parent.right; rightMargin: 96; bottom: parent.bottom; bottomMargin: 60 } button: "no"; text: qsTr("Back") }
    function refuse(): void { nudge.go(1, 0) }
    Nudge { id: nudge; calm: page.calm }
}
