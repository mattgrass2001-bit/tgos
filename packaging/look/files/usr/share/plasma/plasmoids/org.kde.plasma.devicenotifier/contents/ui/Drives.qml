// The list behind the sign: a line for everything that is plugged in.
import QtQuick
import QtQuick.Layouts
import org.kde.kirigami as Kirigami
import org.kde.plasma.core as PlasmaCore
import org.kde.plasma.plasmoid
import org.tgos.look

FocusScope {
    id: board
    required property var owner
    readonly property bool headless: (Plasmoid.containmentDisplayHints & PlasmaCore.Types.ContainmentDrawsPlasmoidHeading) !== 0        // the tray draws the title

    Layout.preferredWidth: Math.round(340 * owner.letters)
    Layout.minimumWidth: Layout.preferredWidth
    Layout.maximumWidth: Layout.preferredWidth
    Layout.preferredHeight: Math.min((headless ? 0 : 36) + (rows.empty ? 40 : rows.implicitHeight) + 16, owner.room)
    Layout.minimumHeight: Layout.preferredHeight
    Layout.maximumHeight: Layout.preferredHeight
    focus: true

    // the arrow keys go from line to line, Escape closes
    function step(forward: bool): void {
        const from = Window.activeFocusItem ?? board;
        let next = from.nextItemInFocusChain(forward);
        while (next?.aside && next !== from) { next = next.nextItemInFocusChain(forward) }
        if (next && next !== from) { next.forceActiveFocus(forward ? Qt.TabFocusReason : Qt.BacktabFocusReason) }
    }
    Keys.onDownPressed: step(true)
    Keys.onUpPressed: step(false)
    Keys.onEscapePressed: owner.expanded = false

    // what the keyboard is on has to be seen
    readonly property Item at: activeFocus ? Window.activeFocusItem : null
    onAtChanged: {
        for (let part = at; part; part = part.parent) {
            if (part === rows) {
                const top = at.mapToItem(rows, 0, 0).y;
                list.contentY = Math.max(top + at.height - list.height, Math.min(list.contentY, top));
                return;
            }
        }
    }

    RowLayout {
        id: head
        anchors { left: parent.left; right: parent.right; top: parent.top; margins: 8 }
        height: 36
        visible: !board.headless
        spacing: 6
        Title { Layout.fillWidth: true; Layout.leftMargin: 10; text: Plasmoid.title; horizontalAlignment: Text.AlignLeft }
        Push {
            visible: board.owner.devices.unmountableCount > 1
            iconName: "media-eject-symbolic"
            iconSize: 16
            text: i18nd("plasma_applet_org.kde.plasma.devicenotifier", "Remove All")
            onClicked: board.owner.devices.unmountAllRemovables()
        }
    }

    Text {
        anchors { left: parent.left; right: parent.right; top: board.headless ? parent.top : head.bottom; margins: 8; topMargin: board.headless ? 8 : 0 }
        height: 40
        leftPadding: 10
        rightPadding: 10
        visible: rows.empty
        text: board.owner.nothing
        textFormat: Text.PlainText
        color: Kirigami.Theme.disabledTextColor
        font: Kirigami.Theme.defaultFont
        fontSizeMode: Text.HorizontalFit
        minimumPointSize: 8
        horizontalAlignment: Text.AlignLeft
        verticalAlignment: Text.AlignVCenter
        renderType: Text.NativeRendering
    }

    Flickable {
        id: list
        anchors { fill: parent; margins: 8; topMargin: board.headless ? 8 : 44 }
        contentHeight: rows.implicitHeight
        interactive: contentHeight > height + 1
        clip: interactive
        boundsBehavior: Flickable.StopAtBounds
        Rows {
            id: rows
            width: list.width
            devices: board.owner.devices
            shown: board.owner.expanded
            onEnded: well => board.owner.tell(well)
        }
    }
    Bar { view: list }
}
