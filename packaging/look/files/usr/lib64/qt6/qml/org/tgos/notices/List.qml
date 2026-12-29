// The notices that are kept, the newest first and those of one program together. As high as they are, and no higher than there is room.
import QtQuick
import org.kde.kirigami as Kirigami
import org.kde.notificationmanager as Notices
import org.tgos.look
import "words.js" as Words

FocusScope {
    id: board

    readonly property var words: Words.of(Qt.locale().name)
    property bool open: true             // on the screen. While it is not, nothing is made and nothing moves
    property real room: 400
    property double now: Date.now()
    property bool headless: false        // the tray draws the title, and has "Clear" in it
    onOpenChanged: if (open) { list.forceLayout() }          // the panel asks for its height before it is on the screen
    signal done                          // something was opened, and the panel is in its way

    readonly property bool any: Store.kept > 0
    implicitHeight: any ? Math.min(room, list.y + list.contentHeight) : 36

    Timer { interval: 20000; repeat: true; running: board.open && board.any; triggeredOnStart: true; onTriggered: board.now = Date.now() }

    // where the keyboard goes when the line that had it is gone
    Timer { id: gone; property int row: 0; interval: 1; onTriggered: board.near(row) }
    function near(row: int): void {
        for (const i of [...Array(Math.max(0, list.count - row)).keys()].map(n => row + n).concat([...Array(Math.min(row, list.count)).keys()].reverse())) {
            const line = list.itemAtIndex(i);
            if (line && !line.group) {
                line.take();
                return;
            }
        }
        board.nextItemInFocusChain(true)?.forceActiveFocus(Qt.TabFocusReason);
    }

    Item {
        id: head
        width: parent.width
        height: visible ? 36 : 0
        visible: !board.headless || !board.any
        Title {
            anchors { left: parent.left; leftMargin: 10; right: clear.left; verticalCenter: parent.verticalCenter }
            text: board.any ? board.words.notices : i18nd("plasma_applet_org.kde.plasma.notifications", "No unread notifications")
            font: board.any ? Fonts.title : Kirigami.Theme.defaultFont
            color: board.any ? Kirigami.Theme.textColor : Kirigami.Theme.disabledTextColor
            horizontalAlignment: Text.AlignLeft
            Accessible.role: Accessible.StaticText
            Accessible.name: text                // that there is nothing is said too
        }
        Push {
            id: clear
            anchors.right: parent.right
            visible: board.any && Store.list.expiredNotificationsCount + Store.list.activeNotificationsCount > Store.running
            text: board.words.clear
            onClicked: Store.empty()
        }
    }

    ListView {
        id: list
        anchors { top: head.bottom; topMargin: head.visible ? 4 : 0; left: parent.left; right: parent.right; bottom: parent.bottom }
        model: board.open ? Store.list : null
        clip: interactive
        interactive: contentHeight > height + 1
        boundsBehavior: Flickable.StopAtBounds
        keyNavigationEnabled: false          // the panel goes from button to button
        cacheBuffer: 2000                    // a line that the keyboard goes to next must be there
        highlightFollowsCurrentItem: false
        currentIndex: -1

        add: Transition { NumberAnimation { property: "opacity"; from: 0; to: 1; duration: Kirigami.Units.longDuration; easing.type: Easing.OutCubic } }
        remove: Transition { NumberAnimation { property: "opacity"; to: 0; duration: Kirigami.Units.longDuration / 2; easing.type: Easing.OutCubic } }
        displaced: Transition {
            NumberAnimation { property: "y"; duration: Kirigami.Units.longDuration; easing.type: Easing.OutCubic }
            NumberAnimation { property: "opacity"; to: 1; duration: Kirigami.Units.longDuration; easing.type: Easing.OutCubic }
        }

        delegate: FocusScope {
            id: line
            required property int index
            required property var model
            readonly property bool group: model.isGroup === true
            function take(): void { card.item.forceActiveFocus(Qt.TabFocusReason) }
            readonly property bool member: model.isInGroup === true
            // the last one that is shown of its program has the line for the rest
            readonly property bool folds: member && model.groupChildrenCount > model.expandedGroupChildrenCount || member && model.isGroupExpanded && model.groupChildrenCount > 2
            readonly property bool last: member && (index === list.count - 1 || !Store.list.data(Store.list.index(index + 1, 0), Notices.Notifications.IsInGroupRole) || Store.list.data(Store.list.index(index + 1, 0), Notices.Notifications.IsGroupRole))

            width: list.width - (list.interactive ? 10 : 0)
            height: (line.group ? 32 : card.item ? card.item.implicitHeight + 20 : 0) + (more.visible ? more.height + 4 : 0)

            Item {
                visible: line.group
                width: parent.width
                height: 32
                HoverHandler { id: near }
                Text {
                    anchors { left: parent.left; leftMargin: 10; right: shut.left; verticalCenter: parent.verticalCenter }
                    text: line.group ? line.model.applicationName ?? "" : ""
                    textFormat: Text.PlainText
                    color: Kirigami.Theme.disabledTextColor
                    font: Fonts.small
                    elide: Text.ElideRight
                    horizontalAlignment: Text.AlignLeft
                    renderType: Text.NativeRendering
                }
                Push {
                    id: shut
                    anchors { right: parent.right; rightMargin: 6; verticalCenter: parent.verticalCenter }
                    implicitWidth: 24
                    implicitHeight: 24
                    iconName: "window-close-symbolic"
                    iconSize: 16
                    text: i18nd("plasma_applet_org.kde.plasma.notifications", "Close Group")
                    opacity: near.hovered || visualFocus || down ? 1 : 0
                    onClicked: Store.list.close(Store.list.index(line.index, 0))
                    Behavior on opacity { NumberAnimation { duration: Kirigami.Units.shortDuration; easing.type: Easing.OutCubic } }
                }
            }

            Loader {
                id: card
                active: !line.group
                x: 10
                y: 10
                width: parent.width - 20
                focus: true
                sourceComponent: Card {
                    note: line.model
                    model: Store.list
                    row: line.index
                    listed: true
                    together: line.member
                    bleed: 10
                    room: 320
                    now: board.now
                    activeFocusOnTab: true
                    onOpened: {
                        if (!go() && !goesOn && !note.resident) { Store.list.close(at) }
                        board.done();
                    }
                    onLeaves: board.done()
                    onClosed: if (activeFocus) { gone.row = line.index; gone.restart() }
                    onActiveFocusChanged: if (activeFocus) { list.positionViewAtIndex(line.index, ListView.Contain) }
                }
            }

            Push {
                id: more
                anchors { left: parent.left; leftMargin: 44; bottom: parent.bottom; bottomMargin: 4 }
                visible: line.last && line.folds
                text: line.model.isGroupExpanded ? i18nd("plasma_applet_org.kde.plasma.notifications", "Show Fewer")
                      : i18ndc("plasma_applet_org.kde.plasma.notifications", "Expand to show n more notifications", "Show %1 More", (line.model.groupChildrenCount ?? 0) - (line.model.expandedGroupChildrenCount ?? 0))
                onClicked: line.model.isGroupExpanded = !line.model.isGroupExpanded
            }
        }
    }
    Bar { view: list }
}
