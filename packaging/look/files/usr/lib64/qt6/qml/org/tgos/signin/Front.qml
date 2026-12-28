// The page of the lock and of signing in: the picture, the time, a person, and one field. It only draws and tells what was typed; who may come in is decided by KDE's programs
import QtQuick
import org.kde.kirigami as Kirigami
import org.kde.plasma.private.keyboardindicator as KeyboardIndicator
import org.kde.plasma.workspace.keyboardlayout as Keyboards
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
    property bool optional: false        // both: the button is enough
    property string question             // in the empty field
    property string buttonText
    property bool busy: false
    property string message
    property bool bad: false             // the message is about something that went wrong
    property string hint                 // another way to come in, for example a finger
    property string layout               // the name of the keyboard's language, if there is only one
    property alias wantedLayout: letters.wanted
    property string failed               // what KDE says about a wrong password
    // our own words, and for a language that words.js does not have the ones that KDE has
    readonly property var words: {
        const ours = Words.of(Qt.locale().name);
        return ours.own ? ours : Object.assign(ours, { wrong: failed, finger: i18ndc("plasma_shell_org.kde.plasma.desktop", "@info:usagetip", "(or scan your fingerprint on the reader)") });
    }

    property alias secret: secret.text
    property alias secretShown: secret.shown
    property alias typedName: who.text
    readonly property bool naming: who.activeFocus
    property alias corner: corner
    default property alias more: more.data

    signal sent()
    signal woken()                       // the pointer was moved or pressed while nobody was there
    signal stepped(int by)               // left or right, with nothing typed yet

    readonly property int edge: height < 640 || width < 900 ? 16 : 32
    readonly property bool roomForTime: clock.y + clock.height + 16 <= middle.y
    readonly property real roomForMore: height - 2 * edge - corner.height - 16 - more.y          // what stands below the field scrolls when it is higher

    Kirigami.Theme.inherit: false
    Kirigami.Theme.colorSet: Kirigami.Theme.Complementary

    // where the keyboard belongs
    function typing(): void { (asksName && who.text === "" ? who : asksSecret ? secret : button.visible ? button : nothing).forceActiveFocus(Qt.TabFocusReason) }
    function clear(): void { secret.shown = false; secret.clear() }
    function send(): void {
        if (!awake) {
            woken();                     // the key only woke the page
        } else if (busy) {
            return;                      // a second press while the first one is looked at would be a wrong password of its own
        } else if (asksName && who.text === "") {
            who.forceActiveFocus();
        } else {
            secret.shown = false;
            sent();
        }
    }

    // a page that nobody sees has no next part: Tab wakes it, and the field stays the place for the letters that follow
    function next(event: var): void { event.accepted = !awake; if (!awake) { woken() } }
    // said to the ones who hear the screen, on the screen that has the keyboard
    function tell(text: string): void { Qt.callLater(() => { if (text && awake && front.Window.active) { told.Accessible.announce(text, Accessible.Assertive) } }) }
    onNameChanged: tell(name)

    KeyboardIndicator.KeyState { id: caps; key: Qt.Key_CapsLock }
    KeyboardIndicator.KeyState { id: pad; key: Qt.Key_NumLock; onLockedChanged: letters.numbersOff = false }
    Item { id: nothing; Keys.onTabPressed: event => front.next(event); Keys.onBacktabPressed: event => front.next(event) }                 // has the keyboard where there is nothing to type, so that a key still wakes the page

    Veil { anchors.fill: parent; ownPicture: front.ownPicture; below: front.awake }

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
        width: Math.min(front.width - 2 * front.edge, Math.round(480 * Fonts.grow))
        readonly property real usual: Math.round(Math.min(lowest, front.height * 0.8 - (front.asksSecret ? secret : button).y))
        // the keyboard on the screen covers the lower third or a bit more, and KWin moves only ordinary windows out of its way
        property real lift: Keyboards.KWinVirtualKeyboard.visible ? Math.max(0, Math.round(usual + below.y + below.height - front.height * 0.6)) : 0
        Behavior on lift { NumberAnimation { duration: Kirigami.Units.longDuration; easing.type: Easing.OutCubic } }
        y: Math.max(front.edge, usual - lift)
        spacing: 16
        opacity: front.awake ? 1 : 0           // stays able to take keys: the first one that wakes the page is already the first letter
        Behavior on opacity { NumberAnimation { duration: front.awake ? Kirigami.Units.longDuration : Kirigami.Units.veryLongDuration; easing.type: Easing.OutCubic } }

        Face { anchors.horizontalCenter: parent.horizontalCenter; picture: front.picture }
        Text {
            width: parent.width
            text: front.name
            textFormat: Text.PlainText
            color: Kirigami.Theme.textColor
            font: Fonts.page
            horizontalAlignment: Text.AlignHCenter
            wrapMode: Text.Wrap
            maximumLineCount: 2
            elide: Text.ElideRight
            renderType: Text.NativeRendering
            Accessible.role: Accessible.StaticText
            Accessible.name: text
        }
        Entry {
            id: who
            anchors.horizontalCenter: parent.horizontalCenter
            visible: front.asksName
            enabled: !front.busy
            secret: false
            sends: false
            placeholderText: Gaps.it(i18nd("plasma_login", "Username"))
            onAccepted: front.typing()
            onMoved: letters.numbersOff = !pad.locked
        }
        Entry {
            id: secret
            anchors.horizontalCenter: parent.horizontalCenter
            visible: front.asksSecret
            focus: true
            readOnly: front.busy
            busy: front.busy
            sends: !front.optional
            placeholderText: front.optional && front.words.own ? front.words.optional : front.question
            sendText: front.buttonText
            eyeText: Gaps.it(shown ? i18ndc("libplasma6", "@action:button in text field, tooltip/accessible only, displays placeholders for characters", "Hide Password")
                           : i18ndc("libplasma6", "@action:button in text field, tooltip/accessible only, reveals password chracters", "Show Password"))
            onAccepted: front.send()
            onMoved: letters.numbersOff = !pad.locked
            onStepped: by => front.stepped(by)
            Keys.onTabPressed: event => front.next(event)
            Keys.onBacktabPressed: event => front.next(event)
        }
        Push {
            id: button
            anchors.horizontalCenter: parent.horizontalCenter
            visible: (!front.asksSecret || front.optional) && front.buttonText !== ""
            filled: true
            wordless: false
            width: Math.max(implicitWidth, Math.round(120 * Fonts.grow))         // the one thing to press here, so it is as wide as one
            text: front.buttonText
            onClicked: front.send()
            Keys.onTabPressed: event => front.next(event)
            Keys.onBacktabPressed: event => front.next(event)
        }

        // room for both, so that nothing else moves when one of them comes. What there is stands directly below the field
        Column {
            id: below
            width: parent.width
            height: Math.max(implicitHeight, 64)
            topPadding: -8
            Letters {
                id: letters
                anchors.horizontalCenter: parent.horizontalCenter
                height: 36
                visible: front.asksSecret || front.asksName
                capsLock: caps.locked
                numbersOffText: front.words.numbers
                layout: front.layout
                about: Gaps.it(i18ndc("plasmashellprivateplugin", "Button to change keyboard layout", "Switch layout"))
                onChanged: front.typing()
                onTold: text => front.tell(text)
            }
            Text {
                id: told
                onTextChanged: front.tell(told.text)
                width: parent.width
                height: Math.max(implicitHeight, 36)
                text: front.message || front.hint
                textFormat: Text.PlainText
                color: front.bad && front.message ? Kirigami.Theme.negativeTextColor : Kirigami.Theme.textColor
                font: Kirigami.Theme.defaultFont
                horizontalAlignment: Text.AlignHCenter
                verticalAlignment: Text.AlignVCenter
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
            enabled: front.awake
        }
    }

    Corner {
        id: corner
        anchors { right: parent.right; bottom: parent.bottom; margins: front.edge }
        opacity: middle.opacity
        enabled: front.awake
        powerText: front.words.power
        keyboardText: Gaps.it(i18ndc("plasmashellprivateplugin", "@action:button", "Show On-Screen Keyboard"))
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
