// The performance overlay, at the top left over a game: how many pictures a second it hands to the screen, and in full also the longest wait for one, the graphics card, the processor and the memory.
// Nothing for it is in the game: KWin counts the pictures (pictures.js), and KDE's sensors say the rest (Sensors.qml), only while they are shown.
//
// As long as it shows, KWin puts two pictures together and can't pass the game's on to the screen as it is. So it is off until somebody turns it on, it is only there while a game is in front, and it
// draws itself once a second and no more often: everything in it changes at the same moment, nothing in it moves once it is there, and it has no shadow and no blur. It takes no key, no pointer and no touch.
import QtQuick
import org.kde.layershell as LayerShell
import org.kde.plasma.workspace.dbus as DBus

Item {
    id: meter
    property bool calm: false
    property bool game: false            // a game is the window in use
    property string show: "off"
    readonly property var ways: ["off", "rate", "all"]
    readonly property string word: ({ off: qsTr("Off"), rate: qsTr("Frame rate"), all: qsTr("Everything") })[show]
    signal chosen(string show)
    function turn(by: int): bool { const to = ways[ways.indexOf(show) + by]; if (to) { show = to; chosen(to) } return !!to }
    function next(): void { if (!turn(1)) { turn(1 - ways.length) } }

    readonly property bool counts: game && show !== "off"
    readonly property alias place: pane
    readonly property bool there: pane.visible
    property var now: null               // what stands in it: {rate, longest, lines}
    property var past: []                // the longest waits of the last seconds
    readonly property int seconds: 30
    onCountsChanged: { ask(); if (counts) { now = null; past = []; dry.restart() } else { dry.stop() } }
    Spring { id: shown; target: meter.counts ? 1 : 0; calm: meter.calm }
    function ask(): void {
        DBus.SessionBus.asyncCall({ service: "org.tgos.ConsoleService", path: "/org/tgos/Pictures", iface: "org.tgos.Pictures1", member: "Count", arguments: [new DBus.bool(counts)], signature: "(b)" });
    }
    function came(rate: int, longest: int): void {
        if (!counts) { return }
        dry.restart();
        past = past.concat(longest).slice(-seconds);
        now = { rate: rate, longest: longest, lines: sensors.item?.read() ?? [] };
    }
    Timer { id: dry; interval: 4000; repeat: true; onTriggered: { meter.now = null; meter.ask() } }       // KWin or the service has started anew
    DBus.SignalWatcher {
        busType: DBus.BusType.Session
        service: "org.tgos.ConsoleService"
        path: "/org/tgos/Pictures"
        iface: "org.tgos.Pictures1"
        function dbusCame(rate, longest): void { meter.came(rate, longest) }
    }
    Loader { id: sensors; active: meter.counts && meter.show === "all"; source: "Sensors.qml" }

    Window {
        id: pane
        transientParent: null
        screen: meter.Window.window?.screen ?? null
        visible: shown.value > 0
        readonly property real large: 0.8 * Look.scale          // somebody plays below it: it is smaller than everything else in console mode
        width: 120 * Math.ceil((body.x + body.width) * large / 120)              // a whole number of the screen's dots at each of KWin's scales (Above.qml)
        height: 120 * Math.ceil((body.y + body.height) * large / 120)
        color: "transparent"
        title: "TGOS"
        flags: Qt.FramelessWindowHint | Qt.WindowTransparentForInput | Qt.WindowDoesNotAcceptFocus
        LayerShell.Window.layer: LayerShell.Window.LayerOverlay
        LayerShell.Window.anchors: LayerShell.Window.AnchorTop | LayerShell.Window.AnchorLeft
        LayerShell.Window.keyboardInteractivity: LayerShell.Window.KeyboardInteractivityNone
        LayerShell.Window.activateOnShow: false
        LayerShell.Window.exclusionZone: -1
        LayerShell.Window.scope: "on-screen-display"
        Item {
            scale: pane.large
            transformOrigin: Item.TopLeft
            Rectangle {
                id: body
                readonly property bool full: meter.show === "all"
                x: 30; y: 30
                width: full ? 420 : 170
                height: full ? inside.height + 40 : 64
                radius: Look.key
                opacity: shown.value
                color: Qt.alpha(Look.panel, 0.86)
                Column {
                    id: inside
                    x: 22
                    anchors.verticalCenter: parent.verticalCenter
                    width: parent.width - 2 * x
                    spacing: 14
                    Item {
                        width: parent.width; height: rate.height
                        Words { id: rate; x: body.full ? 0 : (parent.width - width - 10 - unit.width) / 2; sheet: pane.large; text: meter.now?.rate ?? "–"; color: "white"; size: body.full ? Look.large : Look.plain; weight: Font.DemiBold; even: true }
                        Words { id: unit; anchors { left: rate.right; leftMargin: 10; baseline: rate.baseline } sheet: pane.large; text: qsTr("fps"); color: Look.mute; size: Look.small }
                        Words { visible: body.full; anchors { right: parent.right; baseline: rate.baseline } sheet: pane.large; text: meter.now ? qsTr("slowest %1 ms").arg(meter.now.longest) : ""; color: Look.mute; size: Look.small; even: true }
                    }
                    Row {                // the longest wait of each second: a stutter stands out
                        id: bars
                        visible: body.full
                        readonly property real most: Math.max(33, ...meter.past)
                        height: 44
                        spacing: 3
                        Repeater {
                            model: meter.seconds
                            Item {
                                required property int index
                                readonly property int wait: meter.past[index - meter.seconds + meter.past.length] ?? 0
                                width: (inside.width - (meter.seconds - 1) * bars.spacing) / meter.seconds; height: bars.height
                                Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: Math.max(3, parent.height * parent.wait / bars.most); radius: 2; color: parent.wait ? Look.active : Look.edge }
                            }
                        }
                    }
                    Repeater {
                        model: body.full ? meter.now?.lines.length ?? 0 : 0          // the lines stay, and only what they say changes
                        Item {
                            id: line
                            required property int index
                            readonly property var says: meter.now?.lines[index] ?? ({})
                            width: inside.width; height: what.height
                            Words { id: what; sheet: pane.large; text: line.says.text ?? ""; color: Look.mute; size: Look.small }
                            Words { anchors.right: parent.right; sheet: pane.large; text: line.says.value ?? ""; color: Look.text; size: Look.small; even: true }
                        }
                    }
                }
            }
        }
    }
}
