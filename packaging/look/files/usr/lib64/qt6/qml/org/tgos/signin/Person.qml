// Somebody else who has an account here: a small picture and a name
import QtQuick
import QtQuick.Templates as T
import org.kde.kirigami as Kirigami
import org.tgos.look

T.AbstractButton {
    id: person
    property alias picture: face.picture
    property alias sign: face.sign
    implicitWidth: Math.min(220, 40 + name.implicitWidth + 10)
    implicitHeight: 36
    focusPolicy: Qt.TabFocus
    hoverEnabled: true
    Accessible.name: text
    Keys.onReturnPressed: event => { if (!event.isAutoRepeat) { click() } }
    Keys.onEnterPressed: event => { if (!event.isAutoRepeat) { click() } }
    background: Press { hovered: person.hovered; pressed: person.down; chosen: person.visualFocus }
    contentItem: Item {
        Face { id: face; anchors { left: parent.left; leftMargin: 6; verticalCenter: parent.verticalCenter } width: 28; height: 28 }
        Text {
            id: name
            anchors { left: face.right; leftMargin: 6; right: parent.right; rightMargin: 10; verticalCenter: parent.verticalCenter }
            text: person.text
            textFormat: Text.PlainText
            color: Kirigami.Theme.textColor
            font: Kirigami.Theme.defaultFont
            elide: Text.ElideRight
            horizontalAlignment: Text.AlignLeft
            renderType: Text.NativeRendering
        }
    }
}
