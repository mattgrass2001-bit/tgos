// What stands in the small window beside the pointer: a name, and below it a line that says more. It stands in the place of KDE's file with this name.
import QtQuick
import org.kde.kirigami as Kirigami
import org.tgos.look

Item {
    id: root
    property Item toolTip
    property int preferredTextWidth: 360
    readonly property bool named: name.text !== ""

    implicitWidth: Math.ceil(Math.max(named ? Math.min(name.implicitWidth, preferredTextWidth) : 0, more.visible ? Math.min(more.implicitWidth, preferredTextWidth) : 0)) + 12
    implicitHeight: words.implicitHeight + 6

    LayoutMirroring.enabled: Application.layoutDirection === Qt.RightToLeft
    LayoutMirroring.childrenInherit: true
    Kirigami.Theme.colorSet: Kirigami.Theme.Window
    Kirigami.Theme.inherit: false

    // as far from the bar as every other pop-up
    Binding {
        target: root.Window.window
        property: "margin"
        value: 8
        when: root.Window.window !== null && "margin" in root.Window.window
        restoreMode: Binding.RestoreNone
    }

    Column {
        id: words
        anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; margins: 6 }
        spacing: 2
        Text {
            id: name
            width: parent.width
            visible: root.named
            text: root.toolTip?.mainText ?? ""
            textFormat: Text.PlainText
            color: Kirigami.Theme.textColor
            font: Kirigami.Theme.defaultFont
            wrapMode: Text.Wrap
            horizontalAlignment: Text.AlignLeft
            renderType: Text.NativeRendering
        }
        Text {
            id: more
            width: parent.width
            visible: text !== "" && text !== name.text
            text: root.toolTip?.subText ?? ""
            textFormat: root.toolTip?.textFormat ?? Text.PlainText
            color: root.named ? Kirigami.Theme.disabledTextColor : Kirigami.Theme.textColor
            font: root.named ? Fonts.small : Kirigami.Theme.defaultFont
            wrapMode: Text.Wrap
            maximumLineCount: 8
            elide: Text.ElideRight
            horizontalAlignment: Text.AlignLeft
            renderType: Text.NativeRendering
        }
    }
}
