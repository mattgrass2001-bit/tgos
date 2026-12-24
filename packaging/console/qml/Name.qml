// The name of a game: its own lettering when the launcher has saved it, else its name in ours.
import QtQuick

Item {
    id: name
    property var game: null
    property bool centered: false
    height: logo.visible ? logo.height : word.height
    Accessible.role: Accessible.Heading
    Accessible.name: game ? game.name : ""
    Image {
        id: logo
        visible: status === Image.Ready
        anchors.horizontalCenter: name.centered ? parent.horizontalCenter : undefined
        source: name.game?.logo ?? ""
        readonly property real fit: Math.min(760 / Math.max(1, implicitWidth), 260 / Math.max(1, implicitHeight), 2)
        width: implicitWidth * fit; height: implicitHeight * fit
        asynchronous: true
    }
    Text {
        id: word
        visible: !logo.visible
        width: parent.width
        text: name.game ? name.game.name : ""
        textFormat: Text.PlainText
        horizontalAlignment: name.centered ? Text.AlignHCenter : Text.AlignLeft
        wrapMode: Text.Wrap
        maximumLineCount: size > 70 ? 2 : 3
        elide: Text.ElideRight
        lineHeight: 0.95
        color: "white"
        readonly property int size: text.length <= 30 ? 112 : text.length <= 46 ? 84 : 66      // "Warhammer 40,000: Space Marine 2 - Master Crafted Edition" has to fit too
        font { pixelSize: size; weight: Font.Bold; letterSpacing: -3 }
    }
}
