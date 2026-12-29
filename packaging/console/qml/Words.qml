// Every word of console mode. Its letters are drawn as the desktop draws them: by the font's own drawing, for the dots of this screen. Such letters must never be stretched, and everything here
// stands on a sheet that is enlarged to the screen, on buttons that grow and on keys that give way. So they are drawn at the size that they have in the end, and what enlarges them is undone.
// It is said here, at each text, and not once for the program: KDE's part for icons changes how a whole program draws its letters, from the first icon on.
import QtQuick

Item {
    id: words
    property alias text: letters.text
    property alias color: letters.color
    property alias textFormat: letters.textFormat
    property alias wrapMode: letters.wrapMode
    property alias elide: letters.elide
    property alias maximumLineCount: letters.maximumLineCount
    property alias lineHeight: letters.lineHeight
    property alias horizontalAlignment: letters.horizontalAlignment
    readonly property alias lineCount: letters.lineCount
    property real size: Look.plain       // of the letters, in points of the sheet
    property int weight: Font.Normal
    property bool even: false            // all digits are equally wide: a clock doesn't jump
    property real sheet: Look.scale      // how much larger the sheet is than it was drawn
    property real inside: 1              // the same for what they stand on: a button that grows. They keep their size on it
    implicitWidth: letters.implicitWidth / sheet
    implicitHeight: letters.implicitHeight / sheet
    baselineOffset: letters.baselineOffset / sheet
    Accessible.role: Accessible.StaticText
    Accessible.name: text

    Text {
        id: letters
        anchors { centerIn: parent; alignWhenCentered: false }
        width: Math.max(words.width * words.sheet, words.width > words.implicitWidth - 0.01 ? implicitWidth : 0)       // as wide as it needs, and not a hair less: it would end in dots
        scale: 1 / (words.sheet * words.inside)
        renderType: Text.NativeRendering
        Accessible.ignored: true
        font { pixelSize: Math.max(1, Math.round(words.size * words.sheet)); weight: words.weight; features: words.even ? { "tnum": 1 } : {} }
    }
}
