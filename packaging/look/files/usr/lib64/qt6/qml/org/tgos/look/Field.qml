// A field to type into: a soft ground with a thin edge, and a ring in the accent color while somebody types.
import QtQuick
import QtQuick.Templates as T
import org.kde.kirigami as Kirigami

T.TextField {
    id: field
    property real radius: 8              // less where it stands inside something: the corner outside minus the gap
    implicitWidth: 200
    implicitHeight: Math.max(36, contentHeight + 16)
    leftPadding: 10
    rightPadding: 10
    verticalAlignment: TextInput.AlignVCenter
    horizontalAlignment: TextInput.AlignLeft                 // said, because an empty field puts its cursor where the keyboard's language begins, not where the screen's does
    color: Kirigami.Theme.textColor
    placeholderTextColor: Kirigami.Theme.disabledTextColor
    selectionColor: Kirigami.Theme.highlightColor
    selectedTextColor: Kirigami.Theme.highlightedTextColor
    font: Kirigami.Theme.defaultFont
    renderType: Text.NativeRendering
    selectByMouse: true
    hoverEnabled: true
    opacity: enabled ? 1 : 0.65          // its words have the paler color already (see Push.qml)
    Accessible.name: placeholderText

    background: Rectangle {
        radius: field.radius
        color: Qt.alpha(Kirigami.Theme.textColor, 0.07)
        border { width: field.activeFocus ? 2 : 1; color: field.activeFocus ? Kirigami.Theme.highlightColor : Qt.alpha(Kirigami.Theme.textColor, 0.14) }
    }
    Text {
        anchors { fill: parent; leftMargin: field.leftPadding; rightMargin: field.rightPadding }
        visible: field.length === 0 && field.preeditText === ""
        text: field.placeholderText
        textFormat: Text.PlainText
        color: field.placeholderTextColor
        font: field.font
        elide: Text.ElideRight
        horizontalAlignment: Text.AlignLeft
        verticalAlignment: Text.AlignVCenter
        renderType: Text.NativeRendering
    }
}
