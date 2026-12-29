// A few answers one below the other, on the right side of the screen: the resolutions, what to do with a network.
import QtQuick

Item {
    id: choice
    property var request: null           // {title, options: [{text, about, icon or own, marked, what}], done(what)}
    property bool open: false
    property bool calm: false
    property bool held: false
    property var shown: ({ title: "", options: [] })
    readonly property var hints: [{ button: "yes", text: qsTr("Select") }, { button: "no", text: qsTr("Back") }]
    signal chosen(var what)

    function move(x: int, y: int): bool { return list.move(x, y) || nudge.go(x, y) }
    function act(): void { if (!list.act()) { nudge.go(1, 0) } }
    onOpenChanged: if (open) { shown = request; list.at = ""; list.enter() }

    visible: show.value > 0
    enabled: open
    Spring { id: show; target: choice.open ? 1 : 0; response: Look.slow; calm: choice.calm }
    Rectangle { anchors.fill: parent; color: "#8f04060a"; opacity: show.value; MouseArea { anchors.fill: parent; onClicked: choice.refuse() } }
    Rectangle {
        anchors { right: parent.right; top: parent.top; bottom: parent.bottom; margins: 54; bottomMargin: 128 }
        width: 680
        radius: Look.big
        color: Look.panel
        border { width: 2; color: Look.edge }
        opacity: show.value
        transform: Translate { x: 90 * (1 - show.value) + nudge.x; y: nudge.y }
        Accessible.role: Accessible.Dialog
        Accessible.name: choice.shown.title
        Text { id: title; x: 50; y: 46; width: parent.width - 100; text: choice.shown.title; textFormat: Text.PlainText; wrapMode: Text.Wrap; maximumLineCount: 2; elide: Text.ElideRight; color: "white"; font { pixelSize: Look.large; weight: Font.DemiBold } }
        Rows {
            id: list
            anchors { left: parent.left; right: parent.right; top: title.bottom; bottom: parent.bottom; margins: 26; topMargin: 30 }
            card: false
            here: choice.open
            held: choice.held
            calm: choice.calm
            rows: choice.shown.options.map((o, i) => ({ key: String(i), text: o.text, about: o.about, icon: o.icon, own: o.own, marked: o.marked, act: () => choice.chosen(o.what) }))
        }
    }
    function refuse(): void { nudge.go(1, 0) }
    Nudge { id: nudge; calm: choice.calm }
}
