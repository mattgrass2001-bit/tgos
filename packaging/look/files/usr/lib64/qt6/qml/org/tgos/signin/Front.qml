// The page of the lock and of signing in: the picture, the time, a person, and one field. It only draws and tells what was typed; who may come in is decided by KDE's programs
import QtQuick
import org.kde.kirigami as Kirigami
import org.kde.plasma.private.keyboardindicator as KeyboardIndicator
import org.tgos.look
import "words.js" as Words

FocusScope {
    id: front
    property bool awake: true            // somebody is there; without anybody only the time stays
    property bool showsTime: true
    property bool ownPicture: false      // the picture behind the page is TGOS's
    property string name                 // the person, or a question
    property url picture
    property bool asksName: false
    property bool asksSecret: true       // else there is only a button
    property string question             // in the empty field
    property string buttonText
    property bool busy: false
    property string message
    property bool bad: false             // the message is about something that went wrong
    property string hint                 // another way to come in, for example a finger
    property string hintIcon
    readonly property var words: Words.of(Qt.locale().name)

    property alias secret: secret.text
    property alias secretShown: secret.shown
    property alias typedName: who.text
    property alias corner: corner
    default property alias more: more.data

    signal sent()
    signal woken()                       // the pointer was moved or pressed while nobody was there
    signal stepped(int by)               // left or right, with nothing typed yet

    readonly property int edge: height < 640 || width < 900 ? 16 : 32
    readonly property bool roomForTime: clock.y + clock.height + edge <= middle.y

    Kirigami.Theme.inherit: false
    Kirigami.Theme.colorSet: Kirigami.Theme.Complementary

    // where the keyboard belongs
    function typing(): void { (asksName && who.text === "" ? who : asksSecret ? secret : button).forceActiveFocus(Qt.TabFocusReason) }
    function clear(): void { secret.shown = false; secret.clear() }
    function send(): void {
        if (asksName && who.text === "") {
            who.forceActiveFocus();
        } else {
            secret.shown = false;
            sent();
        }
    }

    KeyboardIndicator.KeyState { id: caps; key: Qt.Key_CapsLock }

    // TGOS's own picture is dark, and only needs a little where the words stand. On any other one white letters have to be readable too, so all of it gets darker
    Rectangle { anchors.fill: parent; visible: !front.ownPicture; color: Qt.alpha(Qt.darker(Kirigami.Theme.backgroundColor, 5), 0.58) }
    Shade { visible: front.ownPicture; around: clock; wide: Math.max(230, clock.width / 2 + 40); high: 100 }
    Shade { visible: front.ownPicture; around: middle; wide: 260; high: middle.height / 2 + 30 }
    Shade { visible: front.ownPicture; around: corner; wide: corner.width / 2 + 24; high: 40; strength: 0.7 }

    Clock {
        id: clock
        anchors.horizontalCenter: parent.horizontalCenter
        y: Math.max(front.edge, Math.round(front.height * 0.11))
        visible: opacity > 0
        opacity: front.showsTime && (front.roomForTime || !front.awake) ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: Kirigami.Units.longDuration; easing.type: Easing.OutCubic } }
    }

    Column {
        id: middle
        readonly property real lowest: front.height - front.edge - corner.height - 16 - height
        anchors.horizontalCenter: parent.horizontalCenter
        width: Math.min(front.width - 2 * front.edge, 480)
        y: Math.max(front.edge, Math.round(Math.min(lowest, front.height * 0.8 - secret.y)))
        spacing: 16
        opacity: front.awake ? 1 : 0           // stays able to take keys: the first one that wakes the page is already the first letter
        Behavior on opacity { NumberAnimation { duration: front.awake ? Kirigami.Units.longDuration : Kirigami.Units.veryLongDuration; easing.type: Easing.OutCubic } }

        Face { anchors.horizontalCenter: parent.horizontalCenter; picture: front.picture }
        Text {
            width: parent.width
            text: front.name
            textFormat: Text.PlainText
            color: Kirigami.Theme.textColor
            font { family: Kirigami.Theme.defaultFont.family; pointSize: Kirigami.Theme.defaultFont.pointSize * 1.35; weight: Font.DemiBold }
            horizontalAlignment: Text.AlignHCenter
            wrapMode: Text.Wrap
            maximumLineCount: 2
            elide: Text.ElideRight
            renderType: Text.NativeRendering
        }
        Field {
            id: who
            anchors.horizontalCenter: parent.horizontalCenter
            visible: front.asksName
            enabled: !front.busy
            secret: false
            sends: false
            placeholderText: i18nd("plasma_login", "Username")
            onAccepted: front.typing()
        }
        Field {
            id: secret
            anchors.horizontalCenter: parent.horizontalCenter
            visible: front.asksSecret
            focus: true
            readOnly: front.busy
            busy: front.busy
            capsLock: caps.locked
            placeholderText: front.question
            sendText: front.buttonText
            eyeText: shown ? i18ndc("libplasma6", "@action:button in text field, tooltip/accessible only, displays placeholders for characters", "Hide Password")
                           : i18ndc("libplasma6", "@action:button in text field, tooltip/accessible only, reveals password chracters", "Show Password")
            onAccepted: front.send()
            Keys.onPressed: event => {
                if (text === "" && (event.key === Qt.Key_Left || event.key === Qt.Key_Right)) {
                    front.stepped((event.key === Qt.Key_Right) !== (Application.layoutDirection === Qt.RightToLeft) ? 1 : -1);
                    event.accepted = true;
                }
            }
        }
        Push {
            id: button
            anchors.horizontalCenter: parent.horizontalCenter
            visible: !front.asksSecret && front.buttonText !== ""
            filled: true
            wordless: false
            text: front.buttonText
            onClicked: front.sent()
        }

        // the place of the message stays there, so that nothing moves when one comes
        Item {
            width: parent.width
            height: Math.max(said.implicitHeight, 20)
            Text {
                id: said
                width: parent.width
                readonly property string now: [front.message, caps.locked && front.asksSecret ? i18nd("plasma_login", "Caps Lock is on") : "", front.message ? "" : front.hint].filter(t => t).join("\n")
                text: now
                textFormat: Text.PlainText
                color: front.bad && front.message ? Kirigami.Theme.negativeTextColor : Kirigami.Theme.textColor
                font: Kirigami.Theme.defaultFont
                horizontalAlignment: Text.AlignHCenter
                wrapMode: Text.Wrap
                renderType: Text.NativeRendering
                Accessible.role: Accessible.AlertMessage
                Accessible.name: text
            }
        }

        Column {
            id: more
            width: parent.width
            spacing: 8
            visible: children.length > 0
        }
    }

    Corner {
        id: corner
        anchors { right: parent.right; bottom: parent.bottom; margins: front.edge }
        opacity: middle.opacity
        powerText: front.words.power
        keyboardText: i18ndc("plasmashellprivateplugin", "@action:button", "Show On-Screen Keyboard")
        layoutText: i18ndc("plasmashellprivateplugin", "Button to change keyboard layout", "Switch layout")
        onTyping: front.typing()
    }

    // nothing is pressed that cannot be seen
    MouseArea {
        anchors.fill: parent
        visible: !front.awake
        hoverEnabled: true
        cursorShape: Qt.BlankCursor
        onPressed: front.woken()
        onPositionChanged: { if (moved) { front.woken() } moved = true }
        onVisibleChanged: moved = false
        property bool moved: false       // the first message about the pointer comes with the page, without a hand
    }
}
