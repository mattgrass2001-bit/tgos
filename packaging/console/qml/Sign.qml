// What is printed on a button of the controller in somebody's hands. Letters on Xbox, Nintendo and Steam controllers, on a PlayStation one the four shapes.
import QtQuick

Item {
    id: sign
    property string button               // yes, no, more, cross (the left one), start
    property color color: Look.text
    property real size: 22
    property real inside: 1              // as in Words.qml
    readonly property var letters: ({ xbox: { yes: "A", no: "B", more: "Y", cross: "X" }, nintendo: { yes: "A", no: "B", more: "X", cross: "Y", start: "+" }, playstation: {}, steam: { yes: "A", no: "B", more: "Y", cross: "X" }, "steam-2015": { yes: "A", no: "B", more: "Y", cross: "X" } })
    readonly property var lines: ({ yes: "x", no: "circle", more: "triangle", cross: "square", start: Look.pad === "steam-2015" ? "play" : "menu" })
    readonly property string letter: letters[Look.pad]?.[button] ?? ""
    implicitWidth: size * 1.2
    implicitHeight: size * 1.2
    Words { visible: sign.letter !== ""; anchors.centerIn: parent; text: sign.letter; color: sign.color; inside: sign.inside; size: sign.size; weight: Font.DemiBold }
    Line { visible: sign.letter === ""; anchors.centerIn: parent; size: sign.size * 1.1; name: sign.letter === "" ? sign.lines[sign.button] ?? "" : ""; color: sign.color }
}
