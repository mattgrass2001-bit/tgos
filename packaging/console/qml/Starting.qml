// Between the press of Play and the picture of the game. The game's own picture and name are in Scene.qml.
import QtQuick

Item {
    id: starting
    property var game: null
    property bool calm: false
    property bool held: false
    property bool failed: false
    property bool opened: false          // its window is there, behind or in front of us
    property bool closing: false         // it was there, and perhaps the next one comes
    property bool launcher: false        // the launcher has a window open, which may ask something
    property bool center: true           // the controller has a center button
    property int waited: 0               // seconds since the start
    readonly property bool gaveUp: waited >= 90 && !opened
    readonly property bool busy: !failed && !gaveUp && (!opened || closing)
    readonly property bool helps: launcher && !failed && !opened && waited >= 20
    readonly property bool plays: opened && !closing     // it is there, and somebody looks at this page instead
    readonly property bool again: failed || gaveUp && !launcher
    readonly property string from: !game?.store || game.tool ? "" : { "Epic Games": "Epic Games", "Lutris": "Lutris", "Steam": "Steam" }[game.store] ?? "Heroic"
    signal asked()                       // to see what the launcher wants
    signal resumed()
    signal retried()

    function begin(entry): void { game = entry; failed = opened = false; waited = 0 }
    Timer { interval: 1000; repeat: true; running: !!starting.game && !starting.failed && !starting.opened && !starting.gaveUp; onTriggered: starting.waited++ }

    function move(x: int, y: int): bool { return nudge.go(x, y) }
    function act(): void { if (plays) { resumed() } else if (again) { retried() } else if (helps) { asked() } else { nudge.go(0, 1) } }

    readonly property var hints: (plays || again || helps ? [{ button: "yes", text: plays ? game?.tool ? qsTr("Show %1").arg(game.name) : qsTr("Keep playing") : again ? qsTr("Try again") : qsTr("Show %1").arg(from) }] : []).concat([{ button: "no", text: qsTr("Back") }])
    property real shown: 1
    Column {                             // where the button was that started it
        anchors { left: parent.left; bottom: parent.bottom; leftMargin: 96; bottomMargin: 200 }
        height: 130
        spacing: 16
        transform: Translate { x: nudge.x; y: nudge.y + 30 * (1 - starting.shown) }
        Row {
            spacing: 20
            Ring { visible: starting.busy; anchors.verticalCenter: parent.verticalCenter; calm: starting.calm }
            Text {
                text: starting.failed ? qsTr("It didn’t start.")
                    : starting.opened ? starting.closing ? qsTr("One moment…") : qsTr("Running")
                    : starting.gaveUp ? starting.launcher ? qsTr("It hasn’t opened. Maybe %1 is asking something.").arg(starting.from) : qsTr("It hasn’t opened.")
                    : starting.waited < 20 ? qsTr("Starting…") : qsTr("Still starting. The first time takes longer.")
                textFormat: Text.PlainText; color: Look.text; font { pixelSize: Look.large; weight: Font.DemiBold }
            }
        }
        Text { opacity: starting.center && (starting.busy || starting.opened) ? 1 : 0; text: qsTr("The button in the middle of your controller always brings you back here. Hold it to see what’s open."); color: Look.mute; font.pixelSize: Look.plain }
    }
    function refuse(): void { nudge.go(1, 0) }
    Nudge { id: nudge; calm: starting.calm }
}
