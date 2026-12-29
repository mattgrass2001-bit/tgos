// One line of a panel: a sign, a name, and at its end what it stands at, a switch, a tick or an arrow. The whole line is pressed.
import QtQuick
import QtQuick.Layouts
import QtQuick.Templates as T
import org.kde.kirigami as Kirigami

T.AbstractButton {
    id: line
    property string iconName
    property string about                // small, below the name
    property string value                // at the end
    property bool leads: false           // opens a page
    property bool switches: false        // `on` is shown as a switch
    property bool chooses: false         // `on` is shown as a tick
    property bool on: false
    property bool busy: false
    property bool open: false
    property bool ends: false            // the end of its name matters, as with two devices of one maker

    implicitWidth: 200
    implicitHeight: about !== "" ? Math.max(52, small.implicitHeight + 36) : 40
    leftPadding: 10
    rightPadding: 10
    // for the ones who hear the screen. What is seen follows `on`, so that a switch never shows a state that the system does not have
    checkable: switches || chooses
    checked: on
    onToggled: checked = Qt.binding(() => on)
    focusPolicy: Qt.TabFocus
    hoverEnabled: true
    opacity: enabled ? 1 : 0.65          // its words have the paler color already (see Push.qml)
    Accessible.role: switches || chooses ? Accessible.CheckBox : Accessible.Button
    Accessible.name: text
    Accessible.description: [value, about].filter(t => t).join(", ")
    // once for each press, however long the key is held: what the first one opened would take the second
    Keys.onReturnPressed: event => { if (!event.isAutoRepeat) { click() } }
    Keys.onEnterPressed: event => { if (!event.isAutoRepeat) { click() } }

    background: Press { hovered: line.hovered; pressed: line.down; chosen: line.visualFocus || line.open }

    contentItem: RowLayout {
        spacing: 12
        Kirigami.Icon {
            source: line.iconName
            visible: line.iconName !== ""
            Layout.preferredWidth: 22
            Layout.preferredHeight: 22
            scale: line.down ? 0.92 : 1
            Behavior on scale { NumberAnimation { duration: line.down ? Kirigami.Units.shortDuration / 2 : Kirigami.Units.longDuration; easing.type: Easing.OutCubic } }
        }
        ColumnLayout {
            spacing: 1
            Layout.fillWidth: true
            Text {
                Layout.fillWidth: true
                text: line.text
                textFormat: Text.PlainText
                color: Kirigami.Theme.textColor
                font: Kirigami.Theme.defaultFont
                elide: line.ends ? Text.ElideMiddle : Text.ElideRight
                horizontalAlignment: Text.AlignLeft
                renderType: Text.NativeRendering
            }
            Text {
                id: small
                Layout.fillWidth: true
                visible: line.about !== ""
                text: line.about
                wrapMode: Text.Wrap
                maximumLineCount: 2
                textFormat: Text.PlainText
                color: Kirigami.Theme.disabledTextColor
                font: Fonts.small
                elide: Text.ElideRight
                horizontalAlignment: Text.AlignLeft
                renderType: Text.NativeRendering
            }
        }
        Text {
            visible: line.value !== ""
            Layout.maximumWidth: line.width * 0.5
            text: line.value
            textFormat: Text.PlainText
            color: Kirigami.Theme.disabledTextColor
            font: Kirigami.Theme.defaultFont
            elide: Text.ElideRight
            renderType: Text.NativeRendering
        }
        Busy { visible: line.busy }
        Knob { visible: line.switches; on: line.on; pressed: line.down }
        Kirigami.Icon {
            visible: line.chooses && !line.busy
            source: "checkmark"
            color: Kirigami.Theme.linkColor
            isMask: true
            opacity: line.on ? 1 : 0
            Layout.preferredWidth: 18
            Layout.preferredHeight: 18
            Behavior on opacity { NumberAnimation { duration: Kirigami.Units.shortDuration } }
        }
        Kirigami.Icon {
            visible: line.leads
            source: Application.layoutDirection === Qt.RightToLeft ? "go-previous-symbolic" : "go-next-symbolic"
            opacity: 0.6
            Layout.preferredWidth: 16
            Layout.preferredHeight: 16
        }
    }
}
