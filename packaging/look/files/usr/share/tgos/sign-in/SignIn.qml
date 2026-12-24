// The page for signing in, over KDE's own (see org/kde/plasma/workspace/loginlockscreen/Footer.qml). KDE's program checks the password and starts the desktop
import QtQuick
import org.kde.kirigami as Kirigami
import org.kde.plasma.login as Login
import org.tgos.look
import org.tgos.signin

Front {
    id: page
    // what this page needs from KDE's program is there, and the field takes letters. Until then, and if one of it goes, KDE's own page shows
    readonly property bool works: built && width > 0 && typeof Login.Authenticator.login === "function" && typeof state.handleLoginRequest === "function" && people.count + (state.loginState + 1) > 0
    property bool built: false
    readonly property var state: Login.GreeterState
    readonly property bool typed: state.loginState === 1            // a name is typed instead of chosen
    readonly property var person: people.count > state.userListIndex ? people.objectAt(state.userListIndex) : null
    property bool gone: false

    // these two are found out by usr/libexec/tgos/sign-in
    ownPicture: Qt.application.arguments.includes("own-picture")
    layout: { const name = Qt.application.arguments.find(one => one.startsWith("layout=")); return name ? i18nd("xkeyboard-config", name.slice(7)) : "" }
    asksName: typed
    name: typed ? "" : person?.shownName ?? ""
    picture: typed ? "" : pictureOf(person)
    asksSecret: typed || (person?.needsPassword ?? true)
    question: i18nd("plasma_login", "Password")
    buttonText: i18nd("plasma_login", "Log In")
    Instantiator {
        id: people
        model: Login.UserModel
        delegate: QtObject {
            required property string name
            required property string realName
            required property string icon
            required property bool needsPassword
            readonly property string shownName: realName || name
        }
    }

    // KDE's own drawing of a person stands for "no picture"
    function pictureOf(one: var): string { return !one || one.icon.startsWith("qrc:") ? "" : one.icon }
    function choose(at: int): void { state.loginState = 0; state.userListIndex = at; clear(); message = ""; typing() }
    onStepped: by => { if (!typed && people.count > 1) { choose((state.userListIndex + by + people.count) % people.count) } }
    onSent: {
        const who = typed ? typedName : person?.name ?? "";
        if (who) {
            message = "";
            busy = true;
            state.handleLoginRequest(who, asksSecret ? secret : "");
        }
    }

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
        function onInformationMessage(text) { page.message = text; page.bad = false }
        function onLoginFailed() {
            page.busy = false;
            page.message = page.words.wrong;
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

    corner.sessions: desktops.count > 1 ? Array.from({ length: desktops.count }, (_, at) => ({ text: desktops.objectAt(at)?.display ?? "", on: at === state.sessionIndex, go: () => state.sessionIndex = at })) : []
    Instantiator { id: desktops; model: Login.SessionModel; delegate: QtObject { required property string display } }
    corner.choices: [
        { text: i18ndc("plasma_login", "Suspend to RAM", "Sleep"), icon: "system-suspend-symbolic", here: Login.SessionManagement.canSuspend, go: () => { state.clearPasswords(); Login.SessionManagement.suspend() } },
        { text: i18ndc("plasma_login", "Suspend to disk", "Hibernate"), icon: "system-hibernate-symbolic", here: Login.SessionManagement.canHibernate, go: () => { state.clearPasswords(); Login.SessionManagement.hibernate() } },
        { text: i18nd("plasma_login", "Restart"), icon: "system-reboot-symbolic", here: Login.SessionManagement.canReboot, go: () => Login.SessionManagement.requestReboot(Login.SessionManagement.ConfirmationMode.Skip) },
        { text: i18nd("plasma_login", "Shut Down"), icon: "system-shutdown-symbolic", here: Login.SessionManagement.canShutdown, go: () => Login.SessionManagement.requestShutdown(Login.SessionManagement.ConfirmationMode.Skip) },
    ].filter(one => one.here)

    // the others who have an account here, and a name that is not in the list
    Grid {
        anchors.horizontalCenter: parent.horizontalCenter
        columns: Math.max(1, Math.floor((parent.width + spacing) / 226))
        spacing: 6
        horizontalItemAlignment: Grid.AlignHCenter
        Repeater {
            model: people.count > 1 && !page.state.beyondUserLimit ? people.count : 0
            Person {
                required property int index
                readonly property var one: people.objectAt(index)
                visible: page.typed || index !== page.state.userListIndex
                text: one?.shownName ?? ""
                picture: page.pictureOf(one)
                onClicked: page.choose(index)
            }
        }
        Push {
            visible: !page.typed
            text: i18ndc("plasma_login", "For switching to a username and password prompt", "Other…")
            onClicked: page.state.loginState = 1
        }
    }

    // the start picture before this page and the loading picture after it look the same
    Ground { id: ground; parent: page; width: page.width; height: page.height; z: 3; shown: true }
    FrameAnimation { running: !page.seen; onTriggered: if (currentFrame > 2) { page.seen = true; ground.shown = Qt.binding(() => page.gone) } }
    property bool seen: false

    Component.onCompleted: { built = true; Qt.callLater(typing) }
}
