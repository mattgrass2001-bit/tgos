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

    readonly property var words: Words.of(Qt.locale().name)
    property var games: []
    property var coming: null            // a newer list, kept back while the menu is open
    property bool gamesKnown: false
    readonly property alias rootModel: rootModel
    readonly property alias runnerModel: runnerModel
    readonly property alias processRunner: processRunner

    readonly property int room: Screen.height > 0 ? Screen.height - 90 : 600        // what the bar leaves; asked here, because the menu is on no screen yet when it is made

    Plasmoid.icon: Plasmoid.configuration.icon || "tgos-start"
    toolTipMainText: Plasmoid.title
    toolTipSubText: ""
    preferredRepresentation: compactRepresentation
    hideOnWindowDeactivate: true

    // Looked for after the login, when the pointer comes to the button and when the menu closes. A list that comes while the menu is open waits until it is
    // closed: what somebody is about to press must not become another game.
    function lookForGames(): void {
        files.connectSource("timeout 5 /usr/libexec/tgos/recent-games");
    }

    function take(found: var): void {
        coming = null;
        if (JSON.stringify(found) !== JSON.stringify(games)) {
            games = found;
        }
        Plasmoid.configuration.games = games.length > 0;
    }

    function openGame(game: var): void {
        // a launcher can need ten seconds before it shows anything, so the screen says at once what is coming
        DBus.SessionBus.asyncCall({
            service: "org.kde.plasmashell", path: "/org/kde/osdService", iface: "org.kde.osdService", member: "showText",
            arguments: [new DBus.string("applications-games"), new DBus.string(words.starting.replace("%1", () => game.name))]
        });
        Qt.openUrlExternally(game.open);
    }

    Plasma5Support.DataSource {
        id: files
        engine: "executable"
        onNewData: (source, data) => {
            disconnectSource(source);
            try {
                const found = JSON.parse(data["stdout"]);
                if (root.expanded && root.gamesKnown) { root.coming = found } else { root.take(found) }
            } catch (e) {
                console.warn("tgos start menu: no list of games:", data["stderr"]);
            }
            root.gamesKnown = true;
        }
    }

    Timer {
        interval: 4000
        running: true
        onTriggered: root.lookForGames()
    }

    onExpandedChanged: if (!root.expanded) { closing.restart() }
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
        Accessible.onPressAction: clicked(null)

        onEntered: root.lookForGames()
        onPressed: wasExpanded = root.expanded
        onClicked: root.expanded = !wasExpanded

        Press {
            anchors.centerIn: parent
            width: Math.min(parent.width, parent.height) - 6
            height: width
            radius: 9
            hovered: button.containsMouse
            pressed: button.pressed          // while the menu is open, the bar draws the mark
        }

        Kirigami.Icon {
            anchors.centerIn: parent
            width: Math.round(Math.min(parent.width, parent.height, 60) * 0.64)
            roundToIconSize: false
            height: width
            source: Plasmoid.icon
            scale: button.pressed ? 0.86 : 1
            Behavior on scale { NumberAnimation { duration: button.pressed ? Kirigami.Units.shortDuration / 2 : Kirigami.Units.longDuration; easing.type: button.pressed ? Easing.OutQuad : Easing.OutBack } }
        }

        // a file that is held over the button opens the menu
        DropArea {
            anchors.fill: parent
            onEntered: waiting.start()
            onExited: waiting.stop()
            Timer { id: waiting; interval: 350; onTriggered: root.expanded = true }
        }
    }

    Plasmoid.contextualActions: [
        PlasmaCore.Action {
            text: i18ndc("plasma_applet_org.kde.plasma.kickoff", "@action:inmenu launches kmenuedit", "Edit Applications…")
            icon.name: "kmenuedit"
            onTriggered: processRunner.runMenuEditor()
        }
    ]

    Component.onCompleted: Plasmoid.activationTogglesExpanded = true
}
