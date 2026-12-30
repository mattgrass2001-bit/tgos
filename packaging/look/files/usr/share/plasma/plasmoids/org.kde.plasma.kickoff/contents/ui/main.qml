// TGOS's start button and start menu. The lists of programs, the search and what a program can do come from KDE's own models (org.kde.plasma.private.kicker);
// the menu's face, the games and how it answers are here. The folder has the name of KDE's own menu and stands in its place (see install.sh): a panel then has
// a start button in every version of the system, also in an older one that somebody goes back to, and what was pinned stays pinned in both.
import QtQuick
import QtQuick.Layouts
import org.kde.kirigami as Kirigami
import org.kde.plasma.core as PlasmaCore
import org.kde.plasma.plasma5support as Plasma5Support
import org.kde.plasma.plasmoid
import org.kde.plasma.private.kicker as Kicker
import org.kde.plasma.workspace.dbus as DBus
import org.tgos.look
import "words.js" as Words

PlasmoidItem {
    id: root

    readonly property var words: Words.of(Qt.locale().name, (domain, context, text) => context ? i18ndc(domain, context, text) : i18nd(domain, text))
    property var games: []               // three of these
    property var allGames: []
    property var coming: null            // a newer list, kept back while the menu is open
    property bool gamesKnown: false
    readonly property alias rootModel: rootModel
    readonly property alias runnerModel: runnerModel
    readonly property alias processRunner: processRunner
    // What the menus of a right click cannot do in QML. The start menu comes up without this module too, with KDE's entries alone
    readonly property QtObject more: {
        try {
            return Qt.createQmlObject("import org.tgos.menus\nMenus {}", root);
        } catch (error) {
            console.warn("tgos start menu: the menus of a right click have only KDE's entries:", error);
            return null;
        }
    }

    // what the bar leaves; asked here, because the menu is on no screen yet when it is made
    readonly property int bar: Plasmoid.formFactor === PlasmaCore.Types.Horizontal && compactRepresentationItem ? compactRepresentationItem.height : 0
    readonly property int room: Screen.height > 0 ? Screen.height - Math.max(90, bar + 50) : 600

    Plasmoid.icon: Plasmoid.configuration.icon || "tgos-start"
    toolTipMainText: Plasmoid.title
    toolTipSubText: ""
    preferredRepresentation: compactRepresentation
    // Another window that gets the keyboard closes the menu, but only once the menu itself has had it: what is left over from the last closing must not
    // close the menu that was opened since
    property bool settled: false
    property real openedAt: 0
    hideOnWindowDeactivate: settled

    // Looked for after the login, when the pointer comes to the button, when the menu opens and when it closes. A list that comes while somebody is already using
    // the open menu waits until it is closed: what they are about to press must not become another game.
    property bool touched: false
    property bool failed: false
    readonly property string reader: "timeout 5 /usr/libexec/tgos/recent-games"
    function lookForGames(): void {
        files.connectSource(reader);
        hanging.restart();
    }
    function found(list: var): void {
        hanging.stop();
        failed = list === null && !failed;
        if (list === null) {
            // once more, soon: a menu without its games after one look that went wrong is wrong until the next login
            if (failed) { again.restart() } else { gamesKnown = true }
        } else {
            if (expanded && touched) { coming = list } else { take(list) }
            gamesKnown = true;
        }
    }
    Timer { id: again; interval: 2000; onTriggered: root.lookForGames() }
    // a drive that never answers holds even a program that was told to end
    Timer { id: hanging; interval: 7000; onTriggered: { files.disconnectSource(root.reader); root.found(null) } }

    function take(found: var): void {
        coming = null;
        allGames = found;
        const hidden = Array.from(Plasmoid.configuration.hiddenGames);
        const shown = found.filter(game => !hidden.includes(game.open)).slice(0, 3);
        if (JSON.stringify(shown) !== JSON.stringify(games)) {
            games = shown;
        }
        Plasmoid.configuration.games = games.length > 0;
    }

    function hideGame(game: var): void {
        Plasmoid.configuration.hiddenGames = Array.from(Plasmoid.configuration.hiddenGames).concat(game.open);
        take(allGames);
    }

    // the game that was started last: for a moment its card says so, and a second press does not send the start to the launcher again. Not for longer: the game may have ended at once
    property string starting: ""
    Timer { id: underway; interval: 5000; onTriggered: root.starting = "" }
    function openGame(game: var): void {
        if (game.open === starting) {
            return;
        }
        // a launcher can need ten seconds before it shows anything, so the screen says at once what is coming
        DBus.SessionBus.asyncCall({
            service: "org.kde.plasmashell", path: "/org/kde/osdService", iface: "org.kde.osdService", member: "showText",
            arguments: [new DBus.string("applications-games"), new DBus.string(words.starting.replace("%1", () => game.through || game.name))]
        });
        starting = game.open;
        underway.restart();
        if (game.open.startsWith("app:")) {
            files.connectSource("kstart --application " + game.open.slice(4));      // recent-games gives only names of letters, digits, dots and dashes
        } else {
            Qt.openUrlExternally(game.open);
        }
    }

    Plasma5Support.DataSource {
        id: files
        engine: "executable"
        onNewData: (source, data) => {
            disconnectSource(source);
            if (source !== root.reader) {
                return;
            }
            let list = null;
            try {
                list = JSON.parse(data["stdout"]);
            } catch (e) {
                console.warn("tgos start menu: no list of games:", data["stderr"]);
            }
            root.found(list);
        }
    }

    Timer {
        interval: 4000
        running: true
        onTriggered: root.lookForGames()
    }

    onExpandedChanged: {
        settled = false;
        if (root.expanded) {
            openedAt = Date.now();
            touched = false;
            lookForGames();
        } else {
            closing.restart();
        }
    }
    // the screen with the menu went away or has another size now
    readonly property rect place: Plasmoid.containment?.screenGeometry ?? Qt.rect(0, 0, 0, 0)
    onPlaceChanged: if (expanded) { expanded = false }
    // when the closing window is gone from the screen
    Timer { id: closing; interval: Kirigami.Units.longDuration + 50; onTriggered: if (!root.expanded) { if (root.coming) { root.take(root.coming) } root.lookForGames() } }

    Kicker.RootModel {
        id: rootModel
        autoPopulate: false
        appletInterface: root
        appNameFormat: 0
        flat: true
        sorted: true
        showSeparators: false
        showTopLevelItems: true
        showAllApps: true
        showAllAppsCategorized: false
        showRecentApps: false
        showRecentDocs: false
        showPowerSession: false
        showFavoritesPlaceholder: true
        highlightNewlyInstalledApps: false

        Component.onCompleted: {
            favoritesModel.initForClient("org.kde.plasma.kickoff.favorites.instance-" + Plasmoid.id);
            if (!Plasmoid.configuration.favoritesPortedToKAstats) {
                if (favoritesModel.count < 1) {
                    favoritesModel.portOldFavorites(Plasmoid.configuration.favorites);
                }
                Plasmoid.configuration.favoritesPortedToKAstats = true;
            }
        }
    }

    Kicker.RunnerModel {
        id: runnerModel
        appletInterface: root
        mergeResults: true
        favoritesModel: rootModel.favoritesModel
        // All that KDE's search knows but commands: "display", "sleep" or "reboot" is a word here, and Enter must not run the program that happens to have that name.
        // KRunner (Alt+Space) still takes commands. The consoles of KWin and Plasma's shell, and the profiles of Terminal, are left to it too
        runners: ["krunner_services", "krunner_systemsettings", "bazaarrunner", "krunner-yafti", "calculator", "unitconverter", "org.kde.datetime", "locations", "krunner_placesrunner",
            "krunner_recentdocuments", "plasma-runner-baloosearch", "krunner_bookmarksrunner", "plasma-runner-browserhistory", "plasma-runner-browsertabs", "krunner_webshortcuts", "krunner_sessions",
            "krunner_powerdevil", "kwin-runner-windows", "krunner_charrunner", "krunner_colors", "krunner_dictionary", "krunner_spellcheck", "krunner_keys",
            "krunner_katesessions", "helprunner"]
    }

    Kicker.ProcessRunner { id: processRunner }

    fullRepresentation: Menu { start: root; focus: true }

    compactRepresentation: MouseArea {
        id: button

        property bool wasExpanded: false
        readonly property bool upright: Plasmoid.formFactor === PlasmaCore.Types.Vertical

        implicitWidth: Kirigami.Units.iconSizes.large
        implicitHeight: Kirigami.Units.iconSizes.large
        Layout.minimumWidth: upright ? 0 : height
        Layout.preferredWidth: upright ? -1 : height
        Layout.minimumHeight: upright ? width : 0
        Layout.preferredHeight: upright ? width : -1
        hoverEnabled: true

        Accessible.role: Accessible.Button
        Accessible.name: Plasmoid.title
        Accessible.onPressAction: root.expanded = !root.expanded

        onEntered: root.lookForGames()
        onPressed: wasExpanded = root.expanded
        // the second press of a double click, or one that waited while the PC was busy, does not take the menu away again
        onClicked: if (!wasExpanded || Date.now() - root.openedAt > 300) { root.expanded = !wasExpanded }

        Press {
            anchors.centerIn: parent
            width: Math.min(parent.width, parent.height)
            height: width
            radius: 12
            hovered: button.containsMouse
            pressed: button.pressed          // while the menu is open, the bar draws the mark
        }

        Kirigami.Icon {
            anchors.centerIn: parent
            width: Math.round(Math.min(parent.width, parent.height, 60) * 0.64)
            roundToIconSize: false
            height: width
            source: Plasmoid.icon
            scale: button.pressed ? 0.92 : 1
            Behavior on scale { NumberAnimation { duration: button.pressed ? Kirigami.Units.shortDuration / 2 : Kirigami.Units.longDuration; easing.type: Easing.OutCubic } }
        }
    }

    // The menu of the start button: the places that Windows 10 has there, then the menu itself. A program that is not in the system has no entry
    Component { id: line; PlasmaCore.Action { isSeparator: true } }
    Component {
        id: spot
        PlasmaCore.Action {
            required property string program
            onTriggered: root.more.start(program)
        }
    }
    PlasmaCore.Action { id: ending; text: root.more?.word("ShutDown") ?? ""; icon.name: "system-shutdown" }
    Power { visualParent: ending }
    PlasmaCore.Action {
        id: editing
        text: Say.it(i18ndc("plasma_applet_org.kde.plasma.kickoff", "@action:inmenu launches kmenuedit", "Edit Applications…")).replace("Edit Applications", "Edit Apps")      // the English word of the whole look
        icon.name: "kmenuedit"
        onTriggered: processRunner.runMenuEditor()
    }
    PlasmaCore.Action {
        id: hiddenOnes
        text: root.words.showGames
        icon.name: "view-visible"
        visible: Plasmoid.configuration.hiddenGames.length > 0
        onTriggered: { Plasmoid.configuration.hiddenGames = []; root.take(root.allGames) }
    }
    PlasmaCore.Action {
        id: search
        text: root.more?.word("Search") ?? ""
        icon.name: "search"
        onTriggered: root.expanded = true                   // the cursor stands in its search
    }
    PlasmaCore.Action {
        id: run
        text: root.more?.word("Run") ?? ""
        icon.name: "system-run"
        onTriggered: DBus.SessionBus.asyncCall({ service: "org.kde.krunner", path: "/App", iface: "org.kde.krunner.App", member: "display", arguments: [] })
    }
    // KDE's menus of the bar don't scroll: on a low screen, such as 1920x1080 at 200 %, the upper entries would be above its edge
    readonly property bool low: place.height > 0 && place.height < Kirigami.Units.gridUnit * (hiddenOnes.visible ? 41 : 39)
    function group(programs: var, others = [], visible = true): var {
        const found = programs.map(id => [id, more.program(id)]).filter(x => x[1].name);
        const places = found.map(([id, about]) => spot.createObject(root, { program: id, text: about.name.replace(/&/g, "&&"), "icon.name": about.icon, visible })).concat(others);
        return places.concat(places.length ? line.createObject(root, { visible }) : []);
    }

    // The menu of the bar, wherever it has nothing else. The bar belongs to all that is on it, so another start button may have been here
    PlasmaCore.Action {
        id: showDesktop
        objectName: "tgos-show-desktop"
        text: root.more?.word("ShowDesktop") ?? ""
        icon.name: "user-desktop"
        onTriggered: DBus.SessionBus.asyncCall({
            service: "org.kde.kglobalaccel", path: "/component/kwin", iface: "org.kde.kglobalaccel.Component", member: "invokeShortcut", arguments: [new DBus.string("Show Desktop")]
        })
    }
    PlasmaCore.Action {                                     // Windows has its Task Manager here. An entry that opens a program has the program's own name, as in the start menu
        id: systemMonitor
        readonly property var about: root.more?.program("org.kde.plasma-systemmonitor") ?? ({})
        text: (about.name ?? "").replace(/&/g, "&&")
        icon.name: about.icon ?? ""
        visible: Boolean(about.name)
        onTriggered: root.more.start("org.kde.plasma-systemmonitor")
    }
    // the bar that this start button has put its entries into
    property QtObject onBar: null
    property QtObject barSettings: null
    Connections {
        target: root.onBar
        function onContextualActionsAboutToShow(): void { root.fillBar() }
    }
    Connections {                                           // KDE gives this entry its name again whenever it makes the window of the bar
        target: root.barSettings
        function onChanged(): void { root.nameSettings() }
    }
    // the places on this bar where a program is pinned
    function buttons(id: string): var {
        const found = [];
        for (const applet of Array.from(Plasmoid.containment.applets ?? [])) {
            const all = Array.from(applet.configuration?.launchers ?? []);
            if (all.some(x => more.isLauncherOf(x, id))) {
                found.push({ remove: () => applet.configuration.launchers = all.filter(x => !more.isLauncherOf(x, id)) });
            }
        }
        return found;
    }
    function fillBar(): void {
        if (!onBar || Plasmoid.containment !== onBar) {
            return;                                         // it was moved to another place
        }
        if (!Array.from(onBar.contextualActions).some(x => x?.objectName === showDesktop.objectName)) {
            for (const action of [line.createObject(root), showDesktop, systemMonitor, line.createObject(root)]) {
                onBar.contextualActions.push(action);
            }
        }
        barSettings = onBar.internalAction("configure");
        nameSettings();
    }
    function nameSettings(): void {
        if (barSettings) {
            barSettings.text = more.word("TaskbarSettings");
        }
    }

    Component.onCompleted: {
        Plasmoid.activationTogglesExpanded = true;
        const own = more ? [...group(["io.github.kolunmi.Bazaar", "kcm_powerdevilprofilesconfig", "org.kde.kinfocenter", "kcm_networkmanagement", "org.gnome.DiskUtility", "org.kde.konsole"], [], Qt.binding(() => !low)),
                            ...group(["systemsettings", "org.kde.dolphin"], [search, run]), ending, line.createObject(root)] : [];
        for (const action of [...own, editing, hiddenOnes]) {
            Plasmoid.contextualActions.push(action);
        }
        if (more && [PlasmaCore.Types.Horizontal, PlasmaCore.Types.Vertical].includes(Plasmoid.formFactor)) {
            onBar = Plasmoid.containment;
            fillBar();
        }
    }
}
