// The panel: what is playing, how far it is, its buttons, and the other players when there are several.
import QtQuick
import QtQuick.Layouts
import QtQuick.Templates as T
import org.kde.kirigami as Kirigami
import org.kde.plasma.components as PlasmaComponents
import org.kde.plasma.extras as PlasmaExtras
import org.kde.plasma.private.mpris as Mpris
import org.tgos.look

FocusScope {
    id: board
    required property var owner
    readonly property var player: owner.player

    Layout.preferredWidth: Math.round(340 * owner.letters)
    Layout.minimumWidth: Layout.preferredWidth
    Layout.maximumWidth: Layout.preferredWidth
    Layout.preferredHeight: Math.min(all.implicitHeight + 16, owner.room)
    Layout.minimumHeight: Layout.preferredHeight
    Layout.maximumHeight: Layout.preferredHeight
    focus: true

    readonly property bool open: owner.expanded
    readonly property color white: Kirigami.Theme.highlightedTextColor
    onOpenChanged: if (open) { forceActiveFocus() }

    // up and down go from one to the next, Escape closes; the other keys are the ones that KDE's player has
    function step(forward: bool): void {
        const from = Window.activeFocusItem ?? board, next = from.nextItemInFocusChain(forward);
        if (next && next !== from) { next.forceActiveFocus(forward ? Qt.TabFocusReason : Qt.BacktabFocusReason) }
    }
    function times(rate: real): string { return rate.toLocaleString(Qt.locale(), "f", -128) + "×" }        // 1.5×, in every language
    function choose(row: int): void { if (row >= 0 && row < list.count) { owner.players.currentIndex = row } }
    Keys.onDownPressed: step(true)
    Keys.onUpPressed: step(false)
    Keys.onEscapePressed: owner.expanded = false
    Keys.onPressed: event => {
        const number = event.key >= Qt.Key_0 && event.key <= Qt.Key_9 ? event.key - Qt.Key_0 : -1;
        const tab = event.key === Qt.Key_Backtab || event.key === Qt.Key_Tab;
        event.accepted = true;
        if (tab && event.modifiers & Qt.ControlModifier && list.count > 2) {
            choose((owner.players.currentIndex + (event.key === Qt.Key_Backtab || event.modifiers & Qt.ShiftModifier ? list.count - 1 : 1)) % list.count);
        } else if (event.modifiers & Qt.AltModifier && number >= 0) {
            choose(number === 0 ? 9 : number - 1);
        } else if (event.modifiers & ~Qt.KeypadModifier) {
            event.accepted = false;
        } else if (number >= 0) {
            position.to(position.length * number / 10);
        } else {
            switch (event.key) {
            case Qt.Key_Space:
            case Qt.Key_K: if (!event.isAutoRepeat) { owner.toggle() } break;
            case Qt.Key_P: if (!event.isAutoRepeat) { owner.previous() } break;
            case Qt.Key_N: if (!event.isAutoRepeat) { owner.next() } break;
            case Qt.Key_S: owner.stop(); break;
            case Qt.Key_J: position.by(-5); break;
            case Qt.Key_L: position.by(5); break;
            case Qt.Key_Left: position.by(Application.layoutDirection === Qt.RightToLeft ? 5 : -5); break;
            case Qt.Key_Right: position.by(Application.layoutDirection === Qt.RightToLeft ? -5 : 5); break;
            case Qt.Key_Home: position.to(0); break;
            case Qt.Key_End: position.to(position.length); break;
            default: event.accepted = false;
            }
        }
    }

    // what the keyboard is on, or has chosen, has to be seen
    function reveal(item: Item): void {
        if (item) {
            const top = item.mapToItem(all, 0, 0).y;
            whole.contentY = Math.max(top + item.height - whole.height, Math.min(whole.contentY, top));
        }
    }
    readonly property Item at: activeFocus ? Window.activeFocusItem : null
    onAtChanged: if (at !== board) { reveal(at) }
    Connections { target: board.owner.players; function onCurrentIndexChanged() { board.reveal(list.itemAt(board.owner.players.currentIndex)) } }

    component Words: Text {
        Layout.fillWidth: true
        textFormat: Text.PlainText
        color: Kirigami.Theme.disabledTextColor
        font: Kirigami.Theme.defaultFont
        elide: Text.ElideRight
        maximumLineCount: 1
        horizontalAlignment: Text.AlignLeft
        renderType: Text.NativeRendering
        HoverHandler { id: over }
        PlasmaComponents.ToolTip.text: text
        PlasmaComponents.ToolTip.visible: over.hovered && truncated
        PlasmaComponents.ToolTip.delay: Kirigami.Units.toolTipDelay
    }

    Flickable {
        id: whole
        anchors { fill: parent; margins: 8 }
        contentHeight: all.implicitHeight
        interactive: contentHeight > height + 1
        clip: interactive
        boundsBehavior: Flickable.StopAtBounds

        ColumnLayout {
            id: all
            width: whole.width
            spacing: 0

            Words {
                Layout.preferredHeight: 40
                Layout.leftMargin: 10
                Layout.rightMargin: 10
                visible: !board.player
                verticalAlignment: Text.AlignVCenter
                text: board.owner.nothing
            }

            RowLayout {
                Layout.fillWidth: true
                Layout.margins: 10
                visible: !!board.player
                spacing: 12
                T.AbstractButton {
                    id: cover
                    implicitWidth: 64
                    implicitHeight: 64
                    enabled: board.player?.canRaise ?? false
                    focusPolicy: Qt.TabFocus
                    hoverEnabled: true
                    text: i18ndc("plasma_applet_org.kde.plasma.mediacontroller", "Open player window or bring it to the front if already open", "Open")
                    Accessible.name: text + " " + board.owner.program
                    Keys.onReturnPressed: click()
                    Keys.onEnterPressed: click()
                    onClicked: board.owner.raise()
                    scale: down ? 0.97 : 1
                    Behavior on scale { NumberAnimation { duration: cover.down ? Kirigami.Units.shortDuration / 2 : Kirigami.Units.longDuration; easing.type: Easing.OutCubic } }
                    PlasmaComponents.ToolTip.text: Accessible.name
                    PlasmaComponents.ToolTip.visible: hovered
                    PlasmaComponents.ToolTip.delay: Kirigami.Units.toolTipDelay
                    contentItem: Cover { source: board.player?.artUrl ?? ""; program: board.player?.iconName ?? "" }
                    Press { anchors.fill: parent; hovered: cover.hovered; pressed: cover.down; chosen: cover.visualFocus }
                }
                ColumnLayout {
                    spacing: 2
                    Title {
                        id: title
                        Layout.fillWidth: true
                        text: board.owner.track || board.owner.nothing
                        horizontalAlignment: Text.AlignLeft
                        maximumLineCount: 1
                        HoverHandler { id: onTitle }
                        PlasmaComponents.ToolTip.text: text
                        PlasmaComponents.ToolTip.visible: onTitle.hovered && truncated
                        PlasmaComponents.ToolTip.delay: Kirigami.Units.toolTipDelay
                    }
                    Words { visible: text !== ""; text: [board.owner.artist, board.player?.album ?? ""].filter(t => t).join(" · ") }
                    Words { visible: text !== ""; text: board.owner.program; font: Fonts.small }
                }
            }

            Position {
                id: position
                Layout.fillWidth: true
                Layout.leftMargin: 10
                Layout.rightMargin: 10
                visible: !!board.player
                player: board.player
                playing: board.owner.playing
                open: board.open
            }

            Item {
                id: deeds
                Layout.fillWidth: true
                Layout.topMargin: 6
                Layout.bottomMargin: 4
                Layout.leftMargin: 4
                Layout.rightMargin: 4
                implicitHeight: 36
                visible: board.owner.obeys
                readonly property bool back: Application.layoutDirection === Qt.RightToLeft

                Push {
                    readonly property int stage: board.player?.shuffle ?? Mpris.ShuffleStatus.Unknown
                    anchors.left: parent.left
                    visible: stage !== Mpris.ShuffleStatus.Unknown
                    iconName: "media-playlist-shuffle-symbolic"
                    text: Say.it(i18ndc("plasma_applet_org.kde.plasma.mediacontroller", "@action:button", "Shuffle"))
                    checkable: true
                    checked: stage === Mpris.ShuffleStatus.On
                    opacity: checked || hovered || visualFocus ? 1 : 0.32
                    onClicked: board.player.shuffle = stage === Mpris.ShuffleStatus.On ? Mpris.ShuffleStatus.Off : Mpris.ShuffleStatus.On
                }
                Row {
                    anchors.horizontalCenter: parent.horizontalCenter
                    spacing: 6
                    Push {
                        iconName: deeds.back ? "media-skip-forward-symbolic" : "media-skip-backward-symbolic"
                        text: i18ndc("plasma_applet_org.kde.plasma.mediacontroller", "Play previous track", "Previous Track")
                        enabled: board.player?.canGoPrevious ?? false
                        onClicked: board.owner.previous()
                    }
                    Push {
                        filled: true
                        // its word is white by itself, its sign has the color of the text around it
                        Kirigami.Theme.inherit: false
                        Kirigami.Theme.textColor: blue ? board.white : board.Kirigami.Theme.textColor
                        iconName: board.owner.playing ? "media-playback-pause-symbolic" : "media-playback-start-symbolic"
                        text: board.owner.playing ? i18ndc("plasma_applet_org.kde.plasma.mediacontroller", "Pause playback", "Pause") : i18ndc("plasma_applet_org.kde.plasma.mediacontroller", "Start playback", "Play")
                        enabled: (board.owner.playing ? board.player?.canPause : board.player?.canPlay) ?? false
                        onClicked: board.owner.toggle()
                    }
                    Push {
                        iconName: deeds.back ? "media-skip-backward-symbolic" : "media-skip-forward-symbolic"
                        text: i18ndc("plasma_applet_org.kde.plasma.mediacontroller", "Play next track", "Next Track")
                        enabled: board.player?.canGoNext ?? false
                        onClicked: board.owner.next()
                    }
                }
                Row {
                    anchors.right: parent.right
                    spacing: 6
                    Push {
                        id: pace
                        visible: (board.player?.minimumRate ?? 1) <= 0.75 || (board.player?.maximumRate ?? 1) >= 1.25
                        text: board.times(board.player?.rate ?? 1)
                        Accessible.name: i18nd("plasma_applet_org.kde.plasma.networkmanagement", "Speed") + " " + text
                        open: paces.status === PlasmaExtras.Menu.Open
                        onClicked: paces.openRelative()
                    }
                    Push {
                        readonly property int stage: board.player?.loopStatus ?? Mpris.LoopStatus.Unknown
                        visible: stage !== Mpris.LoopStatus.Unknown
                        iconName: stage === Mpris.LoopStatus.Track ? "media-playlist-repeat-song-symbolic" : "media-playlist-repeat-symbolic"
                        text: stage === Mpris.LoopStatus.Track ? i18nd("plasma_applet_org.kde.plasma.mediacontroller", "Repeat Track") : i18nd("plasma_applet_org.kde.plasma.mediacontroller", "Repeat")
                        checkable: true
                        checked: stage !== Mpris.LoopStatus.None
                        opacity: checked || hovered || visualFocus ? 1 : 0.32
                        onClicked: board.player.loopStatus = stage === Mpris.LoopStatus.None ? Mpris.LoopStatus.Playlist : stage === Mpris.LoopStatus.Playlist ? Mpris.LoopStatus.Track : Mpris.LoopStatus.None
                    }
                }
                PlasmaExtras.Menu { id: paces; visualParent: pace; placement: PlasmaExtras.Menu.TopPosedLeftAlignedPopup }
                Instantiator {
                    model: [0.25, 0.5, 0.75, 1, 1.25, 1.5, 1.75, 2].filter(r => r >= (board.player?.minimumRate ?? 1) && r <= (board.player?.maximumRate ?? 1))
                    PlasmaExtras.MenuItem {
                        required property real modelData
                        text: board.times(modelData)
                        checkable: true
                        checked: board.player?.rate === modelData
                        onClicked: board.player.rate = modelData
                    }
                    onObjectAdded: (index, item) => paces.addMenuItem(item)
                    onObjectRemoved: (index, item) => paces.removeMenuItem(item)
                }
            }

            Rectangle { Layout.fillWidth: true; Layout.margins: 8; Layout.leftMargin: 10; Layout.rightMargin: 10; visible: others.visible; implicitHeight: 1; color: Kirigami.Theme.textColor; opacity: 0.1 }
            ColumnLayout {
                id: others
                Layout.fillWidth: true
                visible: list.count > 2              // KDE's first row is no player: it is whichever plays
                spacing: 2
                Repeater {
                    id: list
                    model: board.owner.players
                    Line {
                        required property int index
                        required property string identity
                        required property string track
                        required property bool isMultiplexer
                        required iconName
                        Layout.fillWidth: true
                        text: isMultiplexer ? Say.it(i18ndc("plasma_applet_org.kde.plasma.mediacontroller", "@action:button", "Choose player automatically")) : identity
                        value: isMultiplexer ? "" : track
                        chooses: true
                        on: board.owner.players.currentIndex === index
                        onClicked: board.choose(index)
                    }
                }
            }
        }
    }
    Bar { view: whole }
}
