// A button of a notice. Its words come from other programs, in any language and length: what does not fit in one line gets a second one, and nothing is cut off.
import QtQuick
import org.kde.kirigami as Kirigami
import org.tgos.look

Push {
    id: act
    framed: !filled
    implicitWidth: word.implicitWidth + 24
    implicitHeight: Math.max(36, word.implicitHeight + 16)
    contentItem: Item {
        implicitWidth: word.implicitWidth
        implicitHeight: word.implicitHeight
        Text {
            id: word
            anchors.centerIn: parent
            width: Math.min(implicitWidth, act.width - 24)
            scale: act.down ? 0.94 : 1
            text: act.text
            textFormat: Text.PlainText
            color: act.filled ? Kirigami.Theme.highlightedTextColor : Kirigami.Theme.textColor
            font: Kirigami.Theme.defaultFont
            horizontalAlignment: Text.AlignHCenter
            wrapMode: Text.Wrap
            renderType: Text.NativeRendering
            Behavior on scale { NumberAnimation { duration: act.down ? Kirigami.Units.shortDuration / 2 : Kirigami.Units.longDuration; easing.type: act.down ? Easing.OutQuad : Easing.OutBack } }
        }
    }
}
