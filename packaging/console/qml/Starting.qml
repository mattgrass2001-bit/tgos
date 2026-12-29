// Between the press of Play and the picture of the game.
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

    Rectangle { anchors.fill: parent; color: "#07090d" }
    Backdrop { anchors.fill: parent; calm: starting.calm; now: true; image: starting.game ? starting.game.hero || starting.game.wide || "" : "" }
    Rectangle { anchors.fill: parent; color: "#8004060a" }
    Name { anchors.centerIn: parent; width: 1500; centered: true; game: starting.game; transform: Translate { x: nudge.x; y: nudge.y } }
    Column {
        anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom; bottomMargin: 92 }
        spacing: 14
        Row {
            anchors.horizontalCenter: parent.horizontalCenter
            spacing: 20
            Ring { visible: starting.busy; anchors.verticalCenter: parent.verticalCenter; calm: starting.calm }
            Text {
                text: starting.failed ? qsTr("It didn’t start.")
                    : starting.opened ? starting.closing ? qsTr("One moment…") : qsTr("Running")
                    : starting.gaveUp ? starting.launcher ? qsTr("It hasn’t opened. Maybe %1 is asking something.").arg(starting.from) : qsTr("It hasn’t opened.")
                    : starting.waited < 20 ? qsTr("Starting…") : qsTr("Still starting. The first time takes longer.")
                textFormat: Text.PlainText; color: Look.text; font.pixelSize: 32
            }
        }
        Text { opacity: starting.center && (starting.busy || starting.opened) ? 1 : 0; anchors.horizontalCenter: parent.horizontalCenter; text: qsTr("The button in the middle of your controller always brings you back here. Hold it to see what’s open."); color: Look.mute; font.pixelSize: 28 }
    }
    Row {
        anchors { right: parent.right; rightMargin: 96; bottom: parent.bottom; bottomMargin: 60 }
        spacing: 44
        Hint { visible: starting.plays || starting.again || starting.helps; button: "yes"; text: starting.plays ? starting.game?.tool ? qsTr("Show %1").arg(starting.game.name) : qsTr("Keep playing") : starting.again ? qsTr("Try again") : qsTr("Show %1").arg(starting.from) }
        Hint { button: "no"; text: qsTr("Back") }
    }
    function refuse(): void { nudge.go(1, 0) }
    Nudge { id: nudge; calm: starting.calm }
}
