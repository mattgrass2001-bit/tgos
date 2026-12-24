// One field to type into, for a name or a secret, with what belongs to it at its end: Caps Lock, an eye, and the arrow that sends it
import QtQuick
import QtQuick.Templates as T
import org.kde.kirigami as Kirigami
import org.tgos.look

T.TextField {
    id: field
    property bool secret: true
    property bool shown: false           // the letters instead of dots
    property bool sends: true            // it has the arrow
    property bool busy: false            // it was sent and there is no answer yet
    property bool capsLock: false
    property string sendText
    property string eyeText
    readonly property bool mirroredNow: LayoutMirroring.enabled

    implicitWidth: 280
    implicitHeight: 36
    leftPadding: mirroredNow ? ends.width + 6 : 10
    rightPadding: mirroredNow ? 10 : ends.width + 6
    verticalAlignment: TextInput.AlignVCenter
    font: Kirigami.Theme.defaultFont
    color: Kirigami.Theme.textColor
    selectionColor: Kirigami.Theme.highlightColor
    selectedTextColor: Kirigami.Theme.highlightedTextColor
    placeholderTextColor: Kirigami.Theme.disabledTextColor
    selectByMouse: true
    renderType: Text.NativeRendering
    echoMode: secret && !shown ? TextInput.Password : TextInput.Normal
    passwordCharacter: "●"
    inputMethodHints: Qt.ImhNoPredictiveText | Qt.ImhNoAutoUppercase | (secret ? Qt.ImhSensitiveData | (shown ? 0 : Qt.ImhHiddenText) : 0)
    Accessible.name: placeholderText
    Accessible.passwordEdit: secret
    hoverEnabled: true

    background: Rectangle {
        radius: 8
        color: Qt.alpha(Kirigami.Theme.textColor, field.activeFocus ? 0.16 : field.hovered ? 0.14 : 0.1)
        border { width: 1; color: field.activeFocus ? Kirigami.Theme.focusColor : Qt.alpha(Kirigami.Theme.textColor, 0.1) }
        Behavior on color { ColorAnimation { duration: Kirigami.Units.shortDuration; easing.type: Easing.OutCubic } }
    }

    Text {
        anchors { fill: parent; leftMargin: field.leftPadding; rightMargin: field.rightPadding }
        visible: field.text === "" && field.preeditText === ""
        text: field.placeholderText
        textFormat: Text.PlainText
        color: field.placeholderTextColor
        font: field.font
        elide: Text.ElideRight
        horizontalAlignment: Text.AlignLeft
        verticalAlignment: Text.AlignVCenter
        renderType: Text.NativeRendering
    }

    Row {
        id: ends
        anchors { right: parent.right; rightMargin: 4; verticalCenter: parent.verticalCenter }
        spacing: 2
        Kirigami.Icon {
            visible: field.secret && field.capsLock
            anchors.verticalCenter: parent.verticalCenter
            width: 16; height: 16
            source: "input-caps-on-symbolic"
        }
        Push {
            visible: field.secret && field.text !== ""
            implicitHeight: 28
            iconSize: 16
            iconName: field.shown ? "view-hidden-symbolic" : "view-visible-symbolic"
            text: field.eyeText
            onClicked: { field.shown = !field.shown; field.forceActiveFocus() }
        }
        Push {
            visible: field.sends && !field.busy
            implicitHeight: 28
            iconSize: 16
            filled: field.text !== ""
            iconName: field.mirroredNow ? "go-previous-symbolic" : "go-next-symbolic"
            text: field.sendText
            onClicked: field.accepted()
        }
        Item {
            visible: field.sends && field.busy
            width: 28; height: 28
            Busy { anchors.centerIn: parent }
        }
    }
}
