// How a game runs: how many pictures a second it hands to the screen, the longest wait for one, and also the graphics card, the processor and the memory. Nothing for it is in the game: KWin counts the
// pictures (pictures.js) as long as a game is in front, and KDE's sensors say the rest (Sensors.qml).
//
// Beside the menu over a game it says how the last half minute was. The screen is put together for the menu anyway, and nothing is drawn over the game while somebody plays.
//
// As the performance overlay it stays at the top left over the game. As long as it shows, KWin puts two pictures together and can't pass the game's on to the screen as it is, and what KWin draws waits
// behind the game's own work on a full card. So it is off until somebody turns it on, and it draws itself once a second and no more often: everything in it changes at the same moment, nothing in it
// moves once it is there, and it has no shadow and no blur. It takes no key, no pointer and no touch.
import QtQuick
import org.kde.layershell as LayerShell
import org.kde.plasma.workspace.dbus as DBus

Item {
    id: meter
    property bool calm: false
    property bool game: false            // a game is the window in use
    property bool menu: false            // the menu lies over a game
    property bool behind: false          // something else of ours does
    property var win: null               // the game's window
    property string show: "off"
    readonly property var ways: ["off", "rate", "all"]
    readonly property string word: ({ off: qsTr("Off"), rate: qsTr("Frame rate"), all: qsTr("Everything") })[show]
    signal chosen(string show)
    function turn(by: int): bool { const to = ways[ways.indexOf(show) + by]; if (to) { show = to; chosen(to) } return !!to }
    function next(): void { if (!turn(1)) { turn(1 - ways.length) } }

    readonly property bool counts: game
    readonly property bool lies: counts && show !== "off" && !behind          // over the game, as the overlay
    readonly property bool sums: menu && past.length > 1                      // beside the menu
    readonly property alias place: pane
    property bool gone: false            // KWin has closed it, which it does when the screen goes: a TV that is turned off or switched to something else
    Timer { id: back; interval: 2000; onTriggered: meter.gone = false }
    readonly property bool there: pane.visible
    property var now: null               // what stands in it: {rate, longest, lines}
    property var past: []                // the last seconds, {rate, longest}. Not those under the menu: the screen is put together for it, and that is not how the game runs
    readonly property int seconds: 30
    readonly property var said: !sums ? now : { rate: Math.round(past.reduce((sum, second) => sum + second.rate, 0) / past.length), longest: Math.max(...past.map(second => second.longest)), lines: now?.lines ?? [] }
    onCountsChanged: { ask(); if (counts) { afresh(); dry.restart() } else { dry.stop() } }
    onWinChanged: if (win) { afresh() }
    function afresh(): void { now = null; past = [] }
    Spring { id: shown; target: meter.lies || meter.sums ? 1 : 0; calm: meter.calm }
    function ask(): void {
        DBus.SessionBus.asyncCall({ service: "org.tgos.ConsoleService", path: "/org/tgos/Pictures", iface: "org.tgos.Pictures1", member: "Count", arguments: [new DBus.bool(counts)], signature: "(b)" });
    }
    function came(rate: int, longest: int): void {
        if (!counts) { return }
        dry.restart();
        if (menu || behind) { return }
        past = past.concat({ rate: rate, longest: longest }).slice(-seconds);
        now = { rate: rate, longest: longest, lines: sensors.item?.read() ?? [] };
    }
    Timer { id: dry; interval: 4000; repeat: true; onTriggered: { if (!meter.menu) { meter.now = null } meter.ask() } }       // KWin or the service has started anew
    DBus.SignalWatcher {
        busType: DBus.BusType.Session
        service: "org.tgos.ConsoleService"
        path: "/org/tgos/Pictures"
        iface: "org.tgos.Pictures1"
        function dbusCame(rate, longest): void { meter.came(rate, longest) }
    }
    Loader { id: sensors; active: meter.lies && meter.show === "all"; source: "Sensors.qml" }

    Window {
        id: pane
        transientParent: null
        screen: meter.Window.window?.screen ?? null
        visible: shown.value > 0 && !meter.gone
        onVisibleChanged: if (!visible && shown.value > 0 && !meter.gone) { meter.gone = true; back.restart() }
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
                readonly property bool full: meter.sums || meter.show === "all"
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
                    Words { visible: meter.sums; sheet: pane.large; text: qsTr("Last %1 seconds").arg(meter.past.length); color: Look.mute; size: Look.small }
                    Item {
                        width: parent.width; height: rate.height
                        Words { id: rate; x: body.full ? 0 : (parent.width - width - 10 - unit.width) / 2; sheet: pane.large; text: meter.said?.rate ?? "–"; color: "white"; size: body.full ? Look.large : Look.plain; weight: Font.DemiBold; even: true }
                        Words { id: unit; anchors { left: rate.right; leftMargin: 10; baseline: rate.baseline } sheet: pane.large; text: qsTr("fps"); color: Look.mute; size: Look.small }
                        Words { visible: body.full; anchors { right: parent.right; baseline: rate.baseline } sheet: pane.large; text: meter.said ? qsTr("slowest %1 ms").arg(meter.said.longest) : ""; color: Look.mute; size: Look.small; even: true }
                    }
                    Row {                // the longest wait of each second: a stutter stands out
                        id: bars
                        visible: body.full
                        readonly property real most: Math.max(33, ...meter.past.map(second => second.longest))
                        height: 44
                        spacing: 3
                        Repeater {
                            model: meter.seconds
                            Item {
                                required property int index
                                readonly property int wait: meter.past[index - meter.seconds + meter.past.length]?.longest ?? 0
                                width: (inside.width - (meter.seconds - 1) * bars.spacing) / meter.seconds; height: bars.height
                                Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: Math.max(3, parent.height * parent.wait / bars.most); radius: 2; color: parent.wait ? Look.active : Look.edge }
                            }
                        }
                    }
                    Repeater {
                        model: body.full ? meter.said?.lines.length ?? 0 : 0          // the lines stay, and only what they say changes
                        Item {
                            id: line
                            required property int index
                            readonly property var says: meter.said?.lines[index] ?? ({})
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
