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
    property bool wordless: iconName !== "" && !textFirst
    property real radius: 8
    property int iconSize: textFirst ? 16 : 22

    implicitWidth: wordless ? implicitHeight : content.implicitWidth + 20
    implicitHeight: 36
    focusPolicy: Qt.TabFocus
    hoverEnabled: true
    opacity: enabled ? 1 : 0.45
    Accessible.name: text
    Keys.onReturnPressed: click()
    Keys.onEnterPressed: click()

    background: Item {
        Rectangle { anchors.fill: parent; radius: push.radius; visible: push.filled || push.framed; color: push.filled ? Kirigami.Theme.highlightColor : Qt.alpha(Kirigami.Theme.textColor, 0.09) }
        Press { anchors.fill: parent; radius: push.radius; hovered: push.hovered; pressed: push.down; chosen: push.visualFocus || push.open }
    }
    contentItem: Item {
        implicitWidth: content.implicitWidth
        RowLayout {
            id: content
            anchors.centerIn: parent
            spacing: 6
            layoutDirection: push.textFirst ? Qt.RightToLeft : Qt.LeftToRight
            scale: push.down ? 0.94 : 1
            Behavior on scale { NumberAnimation { duration: push.down ? Kirigami.Units.shortDuration / 2 : Kirigami.Units.longDuration; easing.type: push.down ? Easing.OutQuad : Easing.OutBack } }
            Kirigami.Icon { source: push.iconName; visible: push.iconName !== ""; implicitWidth: push.iconSize; implicitHeight: push.iconSize }
            Text {
                visible: !push.wordless && text !== ""
                text: push.text
                textFormat: Text.PlainText
                color: push.filled ? Kirigami.Theme.highlightedTextColor : Kirigami.Theme.textColor
                font: Kirigami.Theme.defaultFont
                renderType: Text.NativeRendering
            }
        }
    }
}
