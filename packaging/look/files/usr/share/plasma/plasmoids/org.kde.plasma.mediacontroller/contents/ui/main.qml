// What is playing, in whichever program. KDE's module talks to the players and picks the one that matters; the sign in the bar, the panel and their buttons are here.
// The folder has the name of KDE's item and stands before it: a version without the look has KDE's player again.
import QtQuick
import org.kde.kirigami as Kirigami
import org.kde.plasma.core as PlasmaCore
import org.kde.plasma.plasmoid
import org.kde.plasma.private.mpris as Mpris
import plasma.applet.org.kde.plasma.mediacontroller as Kde

PlasmoidItem {
    id: root

    readonly property alias players: players
    readonly property var player: players.currentPlayer
    readonly property real letters: Math.max(1, Kirigami.Theme.defaultFont.pointSize / 10)        // everything grows with them
    readonly property int room: Screen.height > 0 ? Screen.height - 90 : 600        // what the bar leaves; asked here, because the panel is on no screen yet when it is made
    readonly property bool inTray: (Plasmoid.containmentDisplayHints & PlasmaCore.Types.ContainmentDrawsPlasmoidHeading) !== 0

    readonly property string track: player?.track ?? ""
    readonly property string artist: player?.artist ?? ""
    readonly property string program: player?.identity ?? ""
    readonly property int stage: player?.playbackStatus ?? Mpris.PlaybackStatus.Unknown
    readonly property bool playing: stage === Mpris.PlaybackStatus.Playing
    readonly property bool active: stage > Mpris.PlaybackStatus.Stopped
    readonly property bool obeys: player?.canControl ?? false
    readonly property string nothing: active ? i18nd("plasma_applet_org.kde.plasma.mediacontroller", "No title") : i18nd("plasma_applet_org.kde.plasma.mediacontroller", "No media playing")

    // each asks first: a player may not be able to
    function toggle(): void { if (playing) { if (player.canPause) { player.Pause() } } else if (player?.canPlay) { player.Play() } }
    function next(): void { if (player?.canGoNext) { player.Next() } }
    function previous(): void { if (player?.canGoPrevious) { player.Previous() } }
    function stop(): void { if (player?.canStop) { player.Stop() } }
    function raise(): void { if (player?.canRaise) { player.Raise() } }
    function louder(steps: int): void { player?.changeVolume(steps * global.volumeStep / 100, true) }

    Mpris.Mpris2Model { id: players }
    Kde.GlobalConfig { id: global }

    toolTipMainText: active ? track || nothing : nothing
    toolTipSubText: !active ? "" : artist
        ? playing ? i18ndc("plasma_applet_org.kde.plasma.mediacontroller", "@info:tooltip %1 is a musical artist and %2 is an app name", "by %1 (%2)\nMiddle-click to pause\nScroll to adjust volume", artist, program)
                  : i18ndc("plasma_applet_org.kde.plasma.mediacontroller", "@info:tooltip %1 is a musical artist and %2 is an app name", "by %1 (paused, %2)\nMiddle-click to play\nScroll to adjust volume", artist, program)
        : playing ? i18ndc("plasma_applet_org.kde.plasma.mediacontroller", "@info:tooltip %1 is an app name", "%1\nMiddle-click to pause\nScroll to adjust volume", program)
                  : i18ndc("plasma_applet_org.kde.plasma.mediacontroller", "@info:tooltip %1 is an app name", "Paused (%1)\nMiddle-click to play\nScroll to adjust volume", program)
    toolTipTextFormat: Text.PlainText
    switchWidth: Kirigami.Units.gridUnit * 14
    switchHeight: Kirigami.Units.gridUnit * 10
    Plasmoid.icon: playing ? "media-playback-playing-symbolic" : stage === Mpris.PlaybackStatus.Paused ? "media-playback-paused-symbolic" : "media-playback-stopped-symbolic"

    // some players stop for a moment between two tracks: the sign stays that long
    Plasmoid.status: active || lingering.running ? PlasmaCore.Types.ActiveStatus : PlasmaCore.Types.PassiveStatus
    onActiveChanged: if (!active) { lingering.restart() }
    Timer { id: lingering; interval: Kirigami.Units.humanMoment }

    compactRepresentation: Sign { owner: root }
    fullRepresentation: Player { owner: root }

    component Deed: PlasmaCore.Action { priority: PlasmaCore.Action.LowPriority }        // only in the menu of the right button: the panel has its own
    Plasmoid.contextualActions: [
        Deed { text: i18ndc("plasma_applet_org.kde.plasma.mediacontroller", "Open player window or bring it to the front if already open", "Open"); icon.name: "go-up-symbolic"; visible: root.player?.canRaise ?? false; onTriggered: root.raise() },
        Deed {
            text: i18ndc("plasma_applet_org.kde.plasma.mediacontroller", "Play previous track", "Previous Track")
            icon.name: Application.layoutDirection === Qt.RightToLeft ? "media-skip-forward" : "media-skip-backward"
            visible: root.obeys
            enabled: root.player?.canGoPrevious ?? false
            onTriggered: root.previous()
        },
        Deed { text: i18ndc("plasma_applet_org.kde.plasma.mediacontroller", "Pause playback", "Pause"); icon.name: "media-playback-pause"; visible: root.playing && (root.player?.canPause ?? false); onTriggered: root.toggle() },
        Deed { text: i18ndc("plasma_applet_org.kde.plasma.mediacontroller", "Start playback", "Play"); icon.name: "media-playback-start"; visible: root.obeys && !root.playing; enabled: root.player?.canPlay ?? false; onTriggered: root.toggle() },
        Deed {
            text: i18ndc("plasma_applet_org.kde.plasma.mediacontroller", "Play next track", "Next Track")
            icon.name: Application.layoutDirection === Qt.RightToLeft ? "media-skip-backward" : "media-skip-forward"
            visible: root.obeys
            enabled: root.player?.canGoNext ?? false
            onTriggered: root.next()
        },
        Deed { text: i18ndc("plasma_applet_org.kde.plasma.mediacontroller", "Stop playback", "Stop"); icon.name: "media-playback-stop"; visible: root.obeys; enabled: root.player?.canStop ?? false; onTriggered: root.stop() },
        Deed { isSeparator: true; visible: root.player?.canQuit ?? false },
        Deed { text: i18ndc("plasma_applet_org.kde.plasma.mediacontroller", "Quit player", "Quit"); icon.name: "application-exit"; visible: root.player?.canQuit ?? false; onTriggered: root.player.Quit() }
    ]

    Component.onCompleted: Plasmoid.removeInternalAction("configure")        // it has no settings
}
