// The page for signing in, over KDE's own (see org/kde/plasma/workspace/loginlockscreen/Footer.qml). KDE's program checks the password and starts the desktop
import QtQuick
import org.kde.kirigami as Kirigami
import org.kde.plasma.login as Login
import org.tgos.look
import org.tgos.signin

Front {
    id: page
    // what this page needs from KDE's program is there, and the field takes letters. Until then, and if one of it goes, KDE's own page shows
    readonly property bool works: built && width > 0 && !!Login.UserModel && !!Login.SessionModel && typeof Login.Authenticator.login === "function" && typeof state.handleLoginRequest === "function" && (typed || !!person?.name)
    property bool built: false
    readonly property var state: Login.GreeterState
    readonly property bool typed: state.loginState === 1            // a name is typed instead of chosen
    readonly property var person: people.count > state.userListIndex ? people.objectAt(state.userListIndex) : null
    property bool gone: false
    property var said: []                // by the password check, since the last try

    // these three are found out by usr/libexec/tgos/sign-in
    function told(what: string): string { return Qt.application.arguments.find(one => one.startsWith(what + "="))?.slice(what.length + 1) ?? "" }
    ownPicture: told("picture") === "own"
    layout: told("layout") ? i18nd("xkeyboard-config", told("layout")) : ""
    readonly property var layouts: told("layouts").split(" ").map(one => one.split(":"))
    // a typed name counts when it is finished: "sam" must not change the letters of "samson"
    wantedLayout: Number(layouts.find(one => one[0] === (typed ? naming ? "" : typedName : person?.name))?.[1] ?? 0)
    asksName: typed
    name: typed ? "" : person?.shownName ?? ""
    picture: typed ? "" : pictureOf(person)
    // Without a password there is a button: an empty field does not say that Return is enough. KDE's list knows only a few of these accounts, so the system is asked too (Bus.qml).
    // The password that such a person types opens their KDE wallet all the same, and without it the wallet asks later. So the field stays beside the button, unless they have no wallet (D-514).
    // When the button opens nothing, there is only the field: nobody is left without a place to type
    readonly property var wallet: typed || person?.name === refused ? undefined : bus.item?.open[person?.name]
    optional: wallet !== undefined && wallet !== "no"
    asksSecret: typed || person?.name === refused || optional || wallet === undefined && (person?.needsPassword ?? true)
    property string refused
    property bool gave                   // a password was sent, and not only the button pressed
    onAsksSecretChanged: { clear(); Qt.callLater(typing) }
    failed: Gaps.other(Gaps.other(i18nd("plasma_login", "Login Failed"), "Login Failed", i18nd("Linux-PAM", "Authentication failure")), "Authentication failure", "Login Failed")
    question: Gaps.it(Gaps.other(i18nd("plasma_login", "Password"), "Password", i18ndc("plasma_shell_org.kde.plasma.desktop", "@info:placeholder in text field", "Password")))
    buttonText: Gaps.it(i18nd("plasma_login", "Log In"))
    Instantiator {
        id: people
        model: Login.UserModel
        delegate: QtObject {
            required property string name
            required property string realName
            required property string icon
            required property bool needsPassword
            readonly property string shownName: !realName ? name : page.twice.includes(realName) ? `${realName} (${name})` : realName
        }
    }

    // two people of one name, or one person with two accounts: then the name of the account stands beside it
    readonly property var twice: Array.from({ length: people.count }, (_, at) => people.objectAt(at)?.realName ?? "").filter((one, at, all) => one && all.indexOf(one) !== at)

    // KDE's own drawing of a person stands for "no picture"
    function pictureOf(one: var): string { return !one || one.icon.startsWith("qrc:") ? "" : one.icon }
    property double chosen: 0
    // the others move up when somebody was chosen: the second press of a double-click would hit the next one
    function pressed(at: int): void { if (Date.now() - chosen > Application.styleHints.mouseDoubleClickInterval) { chosen = Date.now(); choose(at) } }
    function choose(at: int): void { state.loginState = 0; state.userListIndex = at; refused = ""; clear(); message = ""; typing() }
    onStepped: by => { if (!typed && people.count > 1) { choose((state.userListIndex + by + people.count) % people.count) } }
    onSent: {
        if (night.opacity > 0.5) { return }                         // Enter only woke the page
        const who = typed ? typedName : person?.name ?? "";
        if (who) {
            message = "";
            said = [];
            busy = true;
            gave = asksSecret && !(optional && secret === "");
            state.handleLoginRequest(who, asksSecret ? secret : "");
        }
    }

    // there is always an answer, also when the system gives none
    Timer { interval: 12000; running: page.busy && !page.gone; onTriggered: if (!page.message) { page.message = page.words.slow; page.bad = false } }
    Timer { interval: 60000; running: page.busy && !page.gone; onTriggered: { page.busy = false; page.clear(); page.typing(); bus.item?.again() } }
    Loader { id: bus; source: "file:///usr/share/tgos/sign-in/Bus.qml" }

    // both screens of a PC show the same letters
    onSecretChanged: { if (typed) { state.userPromptPassword = secret } else { state.userListPassword = secret } if (secret !== "" && bad) { message = ""; bad = false } }
    onTypedNameChanged: if (typed) { state.userPromptUsername = typedName }
    Connections {
        target: page.state
        function onUserListPasswordChanged() { if (!page.typed && page.secret !== page.state.userListPassword) { page.secret = page.state.userListPassword } }
        function onUserPromptPasswordChanged() { if (page.typed && page.secret !== page.state.userPromptPassword) { page.secret = page.state.userPromptPassword } }
        function onUserPromptUsernameChanged() { if (page.typed && page.typedName !== page.state.userPromptUsername) { page.typedName = page.state.userPromptUsername } }
        function onLoginStateChanged() { page.message = ""; Qt.callLater(page.typing) }
    }
    Connections {
        target: Login.Authenticator
        // an account that is locked or has expired: the system says so, and right after it that signing in failed. For a wrong password it says only that, in its own words
        function onInformationMessage(text) {
            if (text && text !== "Authentication failure" && text !== i18nd("Linux-PAM", "Authentication failure")) { page.said = [...page.said, text]; page.message = page.said.join("\n"); page.bad = false }
        }
        // KDE's daemon says this twice for one try, so the reason stays until the next one
        function onLoginFailed() {
            page.busy = false;
            if (!page.asksSecret || page.optional) { page.refused = page.person?.name ?? "" }
            page.message = page.said.length ? page.said.join("\n") : page.gave ? page.words.wrong : page.failed;
            page.bad = true;
            page.clear();
            Qt.callLater(page.typing);           // KDE's page below takes the keyboard for itself at the same moment
        }
        function onLoginSucceeded() { page.gone = true }
    }
    // KDE's page below has the picture made dim and blurred as soon as somebody is there. This page shows the picture as it is
    Connections { target: page.state; function onActiveWindowChanged() { if (page.works) { Qt.callLater(() => Login.BlurScreenBridge.activeWindow = null) } } }
    // the keyboard belongs to this page, whatever the page below does. Looked at a moment later: between two parts of this page nobody has it
    Connections { target: page.Window.window; function onActiveFocusItemChanged() { Qt.callLater(page.keep) } }
    function keep(): void {
        let one = page.Window.activeFocusItem;
        while (one && one !== page) { one = one.parent }
        if (!one && page.works) { page.typing() }
    }
    onWorksChanged: Qt.callLater(typing)

    corner.sessions: desktops.count > 1 ? Array.from({ length: desktops.count }, (_, at) => ({ text: desktops.objectAt(at)?.display ?? "", on: at === state.sessionIndex, go: () => state.sessionIndex = at })) : []
    Instantiator { id: desktops; model: Login.SessionModel; delegate: QtObject { required property string display } }
    corner.choices: [
        { text: Gaps.it(i18ndc("plasma_login", "Suspend to RAM", "Sleep")), icon: "system-suspend-symbolic", here: Login.SessionManagement.canSuspend, go: () => { state.clearPasswords(); Login.SessionManagement.suspend() } },
        { text: Gaps.it(i18ndc("plasma_login", "Suspend to disk", "Hibernate")), icon: "system-hibernate-symbolic", here: Login.SessionManagement.canHibernate, go: () => { state.clearPasswords(); Login.SessionManagement.hibernate() } },
        { text: Gaps.it(i18nd("plasma_login", "Restart")), icon: "system-reboot-symbolic", here: Login.SessionManagement.canReboot, go: () => page.end(0, () => Login.SessionManagement.requestReboot(Login.SessionManagement.ConfirmationMode.Skip)) },
        { text: Gaps.it(i18nd("plasma_login", "Shut Down")), icon: "system-shutdown-symbolic", here: Login.SessionManagement.canShutdown, go: () => page.end(1, () => Login.SessionManagement.requestShutdown(Login.SessionManagement.ConfirmationMode.Skip)) },
    ].filter(one => one.here)

    // somebody else's desktop may still be open, with work that is not saved
    function end(which: int, go: var): void {
        const domain = "plasma_shell_org.kde.plasma.desktop", others = bus.item?.others ?? 0;
        if (others === 0) {
            go();
        } else {
            corner.ask(Gaps.it(i18ndp(domain, "One other user is currently logged in. If the computer is shut down or restarted, that user may lose work.",
                                      "%1 other users are currently logged in. If the computer is shut down or restarted, those users may lose work.", others), others),
                [{ text: Gaps.word(i18nd(domain, "&Cancel")), icon: "dialog-cancel-symbolic", go: () => {} },
                 { text: Gaps.word(which ? i18nd(domain, "&Shut Down Now") : i18nd(domain, "&Restart Now")), icon: which ? "system-shutdown-symbolic" : "system-reboot-symbolic", go }]);
        }
    }

    // nobody was here for ten minutes: black, so that nothing burns into the screen. KDE's program tells when somebody comes
    Timer { interval: 600000; running: page.state.activeWindow === null && !page.busy; onTriggered: night.opacity = 1 }
    Connections { target: page.state; function onActiveWindowChanged() { night.opacity = 0 } }
    Rectangle { id: night; parent: page; width: page.width; height: page.height; z: 4; color: "#000000"; opacity: 0; visible: opacity > 0; Behavior on opacity { NumberAnimation { duration: Kirigami.Units.veryLongDuration } } }

    // the others who have an account here, and a name that is not in the list. A few stand in one row, many in columns
    Flickable {
        id: scroll
        anchors.horizontalCenter: parent.horizontalCenter
        width: Math.max(parent.width, list.width)
        // when not all of them have room, half a row shows that it goes on
        height: contentHeight <= page.roomForMore ? contentHeight : Math.max(1, Math.floor(page.roomForMore / 42 - 0.5)) * 42 + 18
        contentHeight: list.height
        clip: contentHeight > height
        interactive: clip
        // the one that has the keyboard is never out of sight
        readonly property Item at: page.Window.activeFocusItem
        onAtChanged: if (clip && at?.parent === list) { contentY = Math.max(0, Math.min(contentHeight - height, at.y + at.height / 2 - height / 2)) }

        Grid {
            id: list
            readonly property int each: Math.round(200 * Fonts.grow)
            readonly property int fit: Math.max(1, Math.min(4, Math.floor((page.width - 2 * page.edge + spacing) / (each + spacing))))
            readonly property bool many: people.count > fit
            anchors.horizontalCenter: parent.horizontalCenter
            columns: many ? Math.min(fit, Math.max(3, Math.ceil(people.count / 2))) : Math.max(1, people.count)
            spacing: 6
            Keys.onPressed: event => {
                const all = visibleChildren.filter(one => one.picture !== undefined), across = (event.key === Qt.Key_Right) - (event.key === Qt.Key_Left);
                const by = Application.layoutDirection === Qt.RightToLeft ? -across : across, down = (event.key === Qt.Key_Down) - (event.key === Qt.Key_Up);
                if (across || down) { all[all.findIndex(one => one.activeFocus) + by + down * columns]?.forceActiveFocus(Qt.TabFocusReason) }
                event.accepted = across !== 0 || down !== 0;
            }
            Repeater {
                model: people.count < 14 ? people.count : 0         // more than that are found faster by typing the name
                Person {
                    required property int index
                    readonly property var one: people.objectAt(index)
                    width: list.many ? list.each : implicitWidth
                    visible: page.typed || index !== page.state.userListIndex
                    text: one?.shownName ?? ""
                    picture: page.pictureOf(one)
                    onClicked: page.pressed(index)
                }
            }
            Person {                             // the way back from typing a name
                width: list.many ? list.each : implicitWidth
                visible: page.typed && people.count >= 14
                text: page.person?.shownName ?? ""
                picture: page.pictureOf(page.person)
                onClicked: page.choose(page.state.userListIndex)
            }
            Person {
                width: list.many ? list.each : implicitWidth
                visible: !page.typed
                sign: "system-users-symbolic"
                text: Gaps.it(i18ndc("plasma_login", "For switching to a username and password prompt", "Other…"))
                onClicked: page.state.loginState = 1
            }
        }
    }

    // the start picture before this page and the loading picture after it look the same
    Ground { id: ground; parent: page; width: page.width; height: page.height; z: 3; shown: true }
    FrameAnimation { running: !page.seen; onTriggered: if (currentFrame > 2) { page.seen = true; ground.shown = Qt.binding(() => page.gone) } }
    property bool seen: false

    Component.onCompleted: {
        built = true;
        if (people.count === 0) { state.loginState = 1 }             // accounts that come from elsewhere are in no list
        Qt.callLater(typing);
    }
}
