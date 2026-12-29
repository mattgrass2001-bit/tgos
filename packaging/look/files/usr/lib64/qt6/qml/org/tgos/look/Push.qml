// A button without a frame: a sign, a word, or both.
import QtQuick
import QtQuick.Layouts
import QtQuick.Templates as T
import org.kde.kirigami as Kirigami

T.AbstractButton {
    id: push
    property string iconName
    property bool textFirst: false
    property bool open: false            // a menu or a page of its own is open
    property bool framed: false          // it stands alone, so it needs a ground to be known as a button
    property bool filled: false          // the one button that matters
    readonly property bool blue: filled && enabled       // while it can't be pressed it is as gray as any other: a pale white word on pale blue can't be read
    property bool wordless: iconName !== "" && !textFirst
    property int iconSize: textFirst ? 16 : 22
    property real radius: 8              // less where it stands inside something: the corner outside minus the gap
    readonly property real inside: Math.max(0, radius - 2)

    readonly property real besides: 20 + (iconName !== "" ? iconSize + 6 : 0)   // what stands next to the words
    implicitWidth: wordless ? implicitHeight : Math.ceil(word.implicitWidth) + besides
    implicitHeight: wordless ? 36 : Math.max(36, word.implicitHeight + 16)      // words that don't fit in one line get a second one
    focusPolicy: Qt.TabFocus
    hoverEnabled: true
    opacity: enabled ? 1 : wordless ? 0.45 : 0.65        // the color of a word is already the paler one of what can't be used, and twice as pale it can't be read
    Accessible.name: text
    // once for each press, however long the key is held: what the first one opened would take the second
    Keys.onReturnPressed: event => { if (!event.isAutoRepeat) { click() } }
    Keys.onEnterPressed: event => { if (!event.isAutoRepeat) { click() } }

    background: Item {
        Rectangle { anchors.fill: parent; radius: push.radius; visible: push.filled || push.framed; color: push.blue ? Kirigami.Theme.highlightColor : Qt.alpha(Kirigami.Theme.textColor, 0.09) }
        Press { anchors.fill: parent; radius: push.radius; hovered: push.hovered; pressed: push.down; chosen: push.visualFocus || push.open }
        // on its own color the usual ring can't be seen
        Rectangle { anchors { fill: parent; margins: 2 } visible: push.blue && push.visualFocus; radius: push.inside; color: "transparent"; border { width: 1; color: Kirigami.Theme.highlightedTextColor } }
    }
    contentItem: Item {
        implicitWidth: content.implicitWidth
        RowLayout {
            id: content
            anchors.centerIn: parent
            spacing: 6
            layoutDirection: push.textFirst ? Qt.RightToLeft : Qt.LeftToRight
            scale: push.down ? 0.92 : 1
            Behavior on scale { NumberAnimation { duration: push.down ? Kirigami.Units.shortDuration / 2 : Kirigami.Units.longDuration; easing.type: Easing.OutCubic } }
            Kirigami.Icon { source: push.iconName; visible: push.iconName !== ""; implicitWidth: push.iconSize; implicitHeight: push.iconSize }
            Text {
                id: word
                Layout.maximumWidth: Math.max(1, push.width - push.besides)
                visible: !push.wordless && text !== ""
                text: push.text
                textFormat: Text.PlainText
                color: push.blue ? Kirigami.Theme.highlightedTextColor : Kirigami.Theme.textColor
                font: Kirigami.Theme.defaultFont
                horizontalAlignment: Text.AlignHCenter
                wrapMode: Text.Wrap
                renderType: Text.NativeRendering
            }
        }
    }
}
