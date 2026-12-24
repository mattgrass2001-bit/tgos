// One field to type into, for a name or a secret, with what belongs to it at its end: an eye, and the arrow that sends it
import QtQuick
import QtQuick.Templates as T
import org.kde.config as KConfig
import org.kde.kirigami as Kirigami
import org.tgos.look

T.TextField {
    id: field
    property bool secret: true
    property bool shown: false           // the letters instead of dots
    property bool sends: true            // it has the arrow
    property bool busy: false            // it was sent and there is no answer yet
    property string sendText
    property string eyeText
    readonly property bool mirroredNow: LayoutMirroring.enabled
    signal stepped(int by)               // left or right, with nothing typed yet
    signal moved()                       // a key of the number pad moved instead of giving a number

    implicitWidth: Math.round(280 * Fonts.grow)
    implicitHeight: 36
    leftPadding: mirroredNow ? ends.width + 6 : 10
    rightPadding: mirroredNow ? 10 : ends.width + 6
    horizontalAlignment: TextInput.AlignLeft     // said, so that it is the right one in Arabic
    verticalAlignment: TextInput.AlignVCenter
    font: Kirigami.Theme.defaultFont
    color: Kirigami.Theme.textColor
    selectionColor: Kirigami.Theme.highlightColor
    selectedTextColor: Kirigami.Theme.highlightedTextColor
    placeholderTextColor: Qt.alpha(Kirigami.Theme.textColor, 0.78)        // readable on every picture
    selectByMouse: true
    renderType: Text.NativeRendering
    echoMode: secret && !shown ? TextInput.Password : TextInput.Normal
    passwordCharacter: "●"
    inputMethodHints: Qt.ImhNoPredictiveText | Qt.ImhNoAutoUppercase | (secret ? Qt.ImhSensitiveData | (shown ? 0 : Qt.ImhHiddenText) : 0)
    Accessible.name: placeholderText
    Accessible.passwordEdit: secret
    hoverEnabled: true
    Keys.onPressed: event => {
        if (event.modifiers & Qt.KeypadModifier && (event.key === Qt.Key_Clear || event.key === Qt.Key_Insert || event.key === Qt.Key_Delete || event.key >= Qt.Key_Home && event.key <= Qt.Key_PageDown)) {
            moved();
        } else if (event.isAutoRepeat && (event.key === Qt.Key_Return || event.key === Qt.Key_Enter)) {
            event.accepted = true;       // held a little too long is still one answer
        } else if (text === "" && (event.key === Qt.Key_Left || event.key === Qt.Key_Right)) {
            stepped((event.key === Qt.Key_Right) !== mirroredNow ? 1 : -1);
            event.accepted = true;
        }
    }

    // nobody leaves a password on the screen by walking away
    Timer { id: hide; interval: 10000; running: field.shown; onTriggered: field.shown = false }
    onTextChanged: if (shown) { hide.restart() }

    background: Rectangle {
        radius: 8
        color: Qt.alpha(Kirigami.Theme.textColor, field.activeFocus ? 0.16 : field.hovered ? 0.14 : 0.1)
        border { width: field.activeFocus ? 2 : 1; color: field.activeFocus ? Kirigami.Theme.focusColor : Qt.alpha(Kirigami.Theme.textColor, 0.1) }
        Behavior on color { ColorAnimation { duration: Kirigami.Units.shortDuration; easing.type: Easing.OutCubic } }
    }

    Text {
        anchors { fill: parent; leftMargin: field.mirroredNow ? field.rightPadding : field.leftPadding; rightMargin: field.mirroredNow ? field.leftPadding : field.rightPadding }        // Qt turns margins round, and paddings not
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
        Push {
            visible: field.secret && field.text !== "" && KConfig.KAuthorized.authorize("lineedit_reveal_password")
            implicitHeight: 28
            radius: 4
            iconSize: 16
            iconName: field.shown ? "view-hidden-symbolic" : "view-visible-symbolic"
            text: field.eyeText
            onClicked: { field.shown = !field.shown; field.forceActiveFocus() }
        }
        Push {
            visible: field.sends && !field.busy
            implicitHeight: 28
            radius: 4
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
