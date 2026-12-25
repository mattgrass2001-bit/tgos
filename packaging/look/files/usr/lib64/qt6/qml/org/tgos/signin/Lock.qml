/* TGOS's page for the lock. LockScreen.qml, the file that kscreenlocker knows, loads it, and takes KDE's page when it can't be loaded. This file only draws: KWin holds the lock and
   kscreenlocker asks for the password. */
import QtQuick
import org.kde.kirigami as Kirigami
import org.kde.kscreenlocker as ScreenLocker
import org.kde.plasma.private.accessibility as Accessibility
import org.kde.plasma.private.sessions as Sessions
import org.kde.plasma.workspace.keyboardlayout as Keyboards
import org.tgos.look
import org.tgos.signin

Item {
    id: root
    property bool viewVisible: false

    readonly property string domain: "plasma_shell_org.kde.plasma.desktop"
    property bool awake: false
    // LockScreen.qml takes KDE's page when this is not so for three seconds
    readonly property bool works: typeof authenticator.respond === "function" && typeof authenticator.startAuthenticating === "function" && (width === 0 || front.width > 0) && !!front.words.wrong
    property bool waiting: false         // something was sent, and the check has not asked for it yet
    property bool open: false            // it said yes without asking for anything
    property var way: ({ passwordField: true, expectingPrompt: true, showPrompt: false })

    LayoutMirroring.enabled: Application.layoutDirection === Qt.RightToLeft
    LayoutMirroring.childrenInherit: true

    function wake(): void {
        if (!awake) {
            awake = true;
            Window.window?.requestActivate();
            authenticator.startAuthenticating();
        }
        rest.restart();
    }
    function sleep(): void {
        awake = waiting = false;
        stop();
        front.corner.close();
        front.secretShown = false;
        front.typing();                  // the next letters are a password, wherever the keyboard was
        if (Keyboards.KWinVirtualKeyboard.visible) {
            Keyboards.KWinVirtualKeyboard.active = false;
        }
    }
    function stop(): void {
        Shared.asked = Shared.sent = Shared.more = false;
        authenticator.stopAuthenticating();
    }
    function forget(): void { Shared.secret = ""; front.clear() }
    function say(text: string, bad: bool): void {
        if (text) {
            front.message = text;
            front.bad = bad;
            wake();
        }
    }
    // The answer goes out when the check asks for it. It is not ready for a moment after the page wakes and for two seconds after a wrong password: what is sent then waits.
    // And it waits 1.2 seconds after a refusal: kscreenlocker switches its check off for good, for the right password too, when it refuses five in a row less than two seconds apart
    // (PamAuthenticator, m_unavailable). The system itself takes at least one second for each refusal
    function answer(): void {
        if (Shared.asked && !Shared.early) {
            Shared.asked = waiting = false;
            Shared.sent = true;
            authenticator.respond(front.secret);
        } else {
            waiting = true;
            authenticator.startAuthenticating();
        }
    }
    function wrong(): void {
        const now = !front.bad || front.message !== front.words.wrong;
        Shared.sent = Shared.more = false;
        if (now) {
            say(front.words.wrong, true);
            forget();
            front.typing();
        }
        quiet.restart();
    }

    Connections {
        target: authenticator
        function onAuthenticatorChanged() { Shared.asked = Shared.sent = Shared.more = root.waiting = root.open = false }      // another way was chosen, with a check of its own
        function onLoginFailedDelayStarted(kind) { if (kind === 0) { root.wrong() } }        // at once; the check itself says it two seconds later
        function onFailed(kind) {
            if (kind === 0) {
                Shared.asked = Shared.more = Shared.early = false;
                Shared.early = true;         // from false: the time begins anew
                if (Shared.sent) { root.wrong() }
                authenticator.startAuthenticating();
            }
        }
        function onSucceeded() {
            authenticator.stopAuthenticating();
            // A password was asked for or sent, or a finger opened it. KDE's hadPrompt alone does not say so: it is also true when the check for fingers only said that this PC has no reader (KI-639)
            if (!root.way.expectingPrompt || Shared.asked || Shared.sent || root.waiting || authenticator.hadPrompt && Number(authenticator.authenticatorTypes) !== 0) {
                Qt.quit();
            } else {
                root.open = true;            // no password is set: one press opens
                front.typing();
            }
        }
        function onPromptChanged() { if (authenticator.prompt) { root.prompted(authenticator.prompt, true) } }
        function onPromptForSecretChanged() { if (authenticator.promptForSecret) { root.prompted(authenticator.promptForSecret, root.way.showPrompt) } }
        function onInfoMessageChanged() { root.say(authenticator.infoMessage, false) }
        function onErrorMessageChanged() { root.say(authenticator.errorMessage, true) }
        function onNoninteractiveError(kind, one) { root.say(one.errorMessage, true); quiet.restart() }
    }
    function prompted(text: string, show: bool): void {
        if (Shared.sent) {               // one answer was not enough
            Shared.sent = false;
            Shared.more = true;
            forget();
            Qt.callLater(front.typing);
        }
        Shared.asked = true;
        if (waiting) {
            Qt.callLater(() => { if (Shared.asked && root.waiting) { root.answer() } });      // an answer inside this signal is lost, and the check waits for it for good (KI-630)
        } else if (show || Shared.more) {
            say(text, false);
        }
    }

    // asks the check to be ready for as long as somebody is there: it needs a moment to start, and a check that has ended starts anew
    Timer {
        interval: Shared.asked ? 1000 : 150
        running: root.awake && !authenticator.unlocked
        repeat: true
        onTriggered: authenticator.startAuthenticating()
    }
    Timer { interval: 1200; running: Shared.early; onTriggered: { Shared.early = false; if (Shared.asked && root.waiting) { root.answer() } } }
    // The wheel never turns for good. A check that does not ask is started anew, each time with more patience; one that does not decide is told of, and given up after a minute
    Timer {
        property int patience: 4000
        interval: patience
        running: root.waiting && !Shared.sent && !authenticator.inPasswordDelay
        repeat: true
        onTriggered: { patience = Math.min(2 * patience, 32000); root.stop(); authenticator.startAuthenticating() }
    }
    Timer { interval: 12000; running: Shared.sent; onTriggered: root.say(front.words.slow, false) }
    Timer { interval: 60000; running: Shared.sent; onTriggered: { root.stop(); root.forget(); front.typing(); authenticator.startAuthenticating() } }
    Timer { id: quiet; interval: 6000; onTriggered: { front.message = ""; front.bad = false } }
    Timer {
        id: rest
        interval: 10000
        running: root.awake
        onTriggered: if (front.secret !== "" || Shared.sent || root.waiting || front.corner.open || Keyboards.KWinVirtualKeyboard.visible) { restart() } else { root.sleep() }
    }

    Sessions.SessionManagement {
        id: session
        onAboutToSuspend: root.forget()
    }
    Accessibility.AccessibilityStatus { id: access }
    Connections { target: root.Window.window; function onActiveFocusItemChanged() { if (root.awake) { rest.restart() } } }        // somebody goes through the page with Tab
    ScreenLocker.ActiveScreenMonitor {
        lockscreenState: ScreenLocker.LockscreenState
        window: root.Window.window
        onActiveChanged: if (!active && root.awake && !Shared.sent && !root.waiting) { root.sleep() }        // the pointer went to another screen. A password that is being checked stays in the check
    }

    MouseArea {
        anchors.fill: parent
        hoverEnabled: true
        onPressed: { root.wake(); front.typing() }
        onPositionChanged: root.wake()
    }

    Front {
        id: front
        anchors.fill: parent
        focus: true
        awake: root.awake
        ownPicture: String(wallpaper?.configuration?.Image ?? "").includes("/wallpapers/TGOS")
        showsTime: config.alwaysShowClock && (root.awake || !config.hideClockWhenIdle)
        name: kscreenlocker_userName
        picture: kscreenlocker_userImage ? "file://" + kscreenlocker_userImage.split("/").map(encodeURIComponent).join("/") : ""
        asksSecret: root.way.passwordField && !root.open
        busy: Shared.sent || root.waiting
        question: Gaps.it(Gaps.other(i18nd("plasma_login", "Password"), "Password", i18ndc(root.domain, "@info:placeholder in text field", "Password")))
        buttonText: asksSecret || root.open ? i18ndc(root.domain, "@action:button no-password unlock", "Unlock") : ""
        failed: i18ndc(root.domain, "@info:status", "Unlocking failed")
        hint: access.slowKeysEnabled ? i18ndc(root.domain, "@info:status", "Slow Keys are enabled")
            : !root.open && authenticator.authenticatorTypes & ScreenLocker.Authenticator.Fingerprint ? words.finger : ""

        onWoken: root.wake()
        onSent: {
            if (root.open) {
                Qt.quit();
            } else if (secret !== "" || root.way.showPrompt || Shared.more || !root.way.passwordField) {
                root.answer();
            } else {
                root.wake();             // Enter with nothing typed only wakes the page: the check would count it as a wrong password
                front.typing();
            }
        }
        onSecretChanged: {
            const here = secret !== Shared.secret;               // typed on this screen. The others only show the same dots: one that woke up would take the keyboard away
            Shared.secret = secret;
            if (secret !== "") {
                if (here) { root.wake() }
                if (bad) { message = ""; bad = false }
            }
        }
        Keys.onEscapePressed: { root.forget(); root.sleep() }        // kscreenlocker turns the screen off
        Keys.onPressed: event => { root.wake(); event.accepted = false }

        corner.onEscaped: { root.forget(); root.sleep() }            // as everywhere on this page: kscreenlocker turns the screen off when the key comes up

        corner.choices: [
            { text: Gaps.word(i18ndc(root.domain, "@action:button", "Slee&p")), icon: "system-suspend-symbolic", here: session.canSuspend, go: () => session.suspend() },
            { text: Gaps.word(i18ndc(root.domain, "@action:button", "&Hibernate")), icon: "system-hibernate-symbolic", here: session.canHibernate, go: () => session.hibernate() },
            { text: Gaps.word(i18ndc(root.domain, "@action:button", "Switch &User")), icon: "system-switch-user-symbolic", here: session.canSwitchUser, go: () => session.switchUser() },
        ].filter(one => one.here)

        // the ways to open that were turned on, for example a finger or a card. With the password alone there is nothing to choose
        Row {
            anchors.horizontalCenter: parent.horizontalCenter
            visible: ways.count > 1
            spacing: 6
            Repeater {
                id: ways
                model: ScreenLocker.AuthenticatorModel
                Push {
                    id: one
                    required property int type
                    required property bool passwordField
                    required property bool expectingPrompt
                    required property string tooltip
                    required property bool showPrompt
                    required property bool functional
                    readonly property bool taken: authenticator.authenticator === type
                    text: tooltip
                    framed: taken
                    enabled: functional
                    onClicked: { root.forget(); front.message = ""; authenticator.authenticator = type; front.typing() }
                    onTakenChanged: take()
                    onFunctionalChanged: if (!functional) { root.say(i18ndc(root.domain, "@info:status", "This authentication method is not functioning correctly. Please try another method, and check your system configuration."), true) }
                    Component.onCompleted: take()
                    function take(): void {
                        if (taken) {
                            root.way = { passwordField, expectingPrompt, showPrompt };
                            Qt.callLater(front.typing);
                        }
                    }
                }
            }
        }
    }

    // nobody needs these two to come in: what is playing, and the short message for the volume and the brightness, which kscreenlocker finds by its name
    Loader {
        anchors { left: parent.left; bottom: parent.bottom; margins: front.edge }
        width: Math.min(320, parent.width - front.corner.width - 3 * front.edge)
        active: config.showMediaControls
        opacity: front.corner.opacity
        enabled: root.awake
        source: "file:///usr/lib64/qt6/qml/org/tgos/signin/Playing.qml"
    }
    Loader {
        anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom; bottomMargin: front.edge }
        active: root.viewVisible
        source: "file:///usr/lib64/qt6/qml/org/tgos/signin/Told.qml"
    }
    Connections { target: Shared; function onSecretChanged() { if (front.secret !== Shared.secret) { front.secret = Shared.secret } } }

    Component.onCompleted: { appear.start(); front.typing() }
    NumberAnimation { id: appear; target: root; property: "opacity"; from: 0; to: 1; duration: Kirigami.Units.veryLongDuration; easing.type: Easing.OutCubic }
}
