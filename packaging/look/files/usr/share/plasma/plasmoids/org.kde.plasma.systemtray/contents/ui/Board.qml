// The pop-up of the tray: one title line, and below it the hidden ones as lines, or what one part of Plasma has to show. It is as high as what is in it.
import QtQuick
import QtQuick.Layouts
import org.kde.kirigami as Kirigami
import org.kde.plasma.components as PlasmaComponents
import org.kde.plasma.core as PlasmaCore
import org.kde.plasma.extras as Extras
import org.kde.plasma.plasmoid
import org.tgos.look

FocusScope {
    id: board
    required property var home

    property Item applet: null           // whose content it is
    property Item sheet: null            // the one of the two that is in front; none for the hidden ones
    readonly property bool moving: turning.running
    readonly property int room: home.room - 44
    property alias lines: lines
    readonly property bool scrolls: list.interactive
    property int columns: 1

    readonly property real wide: Math.min(Math.max(Math.round(340 * home.letters), sheet?.wide ?? 0), Screen.width > 0 ? Screen.width - 32 : 1000)
    readonly property real tall: 44 + (sheet ? sheet.height : list.height + 8)
    property real nowWide: wide
    property real nowTall: tall
    Behavior on nowWide { enabled: board.moving; NumberAnimation { duration: Kirigami.Units.longDuration; easing.type: Easing.OutCubic } }
    Behavior on nowTall { enabled: board.moving; NumberAnimation { duration: Kirigami.Units.longDuration; easing.type: Easing.OutCubic } }
    Layout.preferredWidth: nowWide
    Layout.minimumWidth: nowWide
    Layout.maximumWidth: nowWide
    Layout.preferredHeight: nowTall
    Layout.minimumHeight: nowTall
    Layout.maximumHeight: nowTall
    LayoutMirroring.enabled: Application.layoutDirection === Qt.RightToLeft
    LayoutMirroring.childrenInherit: true
    clip: moving
    focus: true

    Timer { id: turning; interval: Kirigami.Units.longDuration + 100 }
    function turn(): void { turning.restart() }

    // what somebody sees next. `softly`: the pop-up is there already
    function go(item: Item, softly: bool): void {
        if (softly && item !== applet) { turn() } else if (!softly) { turning.stop() }
        if (item) {
            const next = [one, two].find(sheet => sheet.applet === item) ?? (sheet === one ? two : one);
            next.applet = item;
            sheet = next;
        } else {
            columns = home.lines.length > 12 ? 2 : 1;
            sheet = null;
            list.contentY = 0;
            came = softly ? home.lines.find(entry => entry?.applet === applet) ?? null : null;
        }
        applet = item;
        gear = (item ?? home).plasmoid.internalAction("configure") ?? null;
        if (softly) { takeKeyboard() }
    }
    function takeKeyboard(): void { Qt.callLater(give) }
    function give(): void { (sheet?.full ?? list).forceActiveFocus() }
    // what is not shown waits in the window that it will be shown in, and keeps its size: Plasma makes some of it before somebody asks for it
    function keep(item: Item): void { if (item && !item.parent) { item.parent = shelf } }
    function store(item: Item): void { item.width = item.width; item.height = item.height; item.parent = shelf }
    FocusScope { id: shelf; visible: false; width: 340; height: 340 }                             // a scope: what waits here must not take the keys

    // the arrow keys go from line to line, Escape goes back and then closes. After a way back they begin where it came from
    property Item came: null
    function step(forward: bool): void {
        const from = Window.activeFocusItem ?? list, next = from.nextItemInFocusChain(forward);
        if (from === list && came?.line) {
            came.forceActiveFocus(Qt.TabFocusReason);
        } else if (next && next !== from) {
            next.forceActiveFocus(forward ? Qt.TabFocusReason : Qt.BacktabFocusReason);
        }
    }
    Keys.onDownPressed: step(true)
    Keys.onUpPressed: step(false)
    Keys.onEscapePressed: if (canGoBack) { goBack() } else { home.close() }
    readonly property Item marked: Window.activeFocusItem
    onMarkedChanged: {
        if (marked?.parent === lines) { list.contentY = Math.max(0, Math.min(marked.y, Math.max(list.contentY, marked.y + marked.height - list.height))) }
    }

    // some have pages of their own, and say so
    readonly property bool hasPage: applet?.backAction?.enabled ?? false
    readonly property bool canGoBack: applet !== null && (home.deeper || hasPage)
    function goBack(): void { if (hasPage) { applet.backAction.trigger() } else { home.back() } }

    // ---- what is in it ------------------------------------------------------------------------------------------------------------------------------

    Item {
        y: 44
        width: parent.width
        height: parent.height - y

        Sheet { id: one; board: board }
        Sheet { id: two; board: board }

        Flickable {
            id: list
            x: 8
            width: board.wide - 16
            height: Math.min(lines.height, board.room - 8)
            contentHeight: lines.height
            interactive: contentHeight > height
            clip: interactive
            boundsBehavior: Flickable.StopAtBounds
            readonly property bool here: board.sheet === null
            enabled: here
            visible: opacity > 0
            opacity: here ? 1 : 0
            transform: Translate {
                y: list.here ? 0 : 10
                Behavior on y { enabled: board.moving; NumberAnimation { duration: Kirigami.Units.longDuration; easing.type: Easing.OutCubic } }
            }
            Behavior on opacity { enabled: board.moving; NumberAnimation { duration: list.here ? Kirigami.Units.longDuration : Kirigami.Units.shortDuration / 2; easing.type: Easing.OutCubic } }

            Item {
                id: lines
                readonly property int count: board.home.lines.length
                width: list.width
                height: count > 0 ? Math.ceil(count / board.columns) * 42 - 2 : 40
                Accessible.role: Accessible.List
                Accessible.name: title.text
                Text {
                    visible: lines.count === 0
                    x: 10
                    width: parent.width - 20
                    height: 40
                    text: board.home.words.none
                    color: Kirigami.Theme.disabledTextColor
                    font: Kirigami.Theme.defaultFont
                    textFormat: Text.PlainText
                    horizontalAlignment: Text.AlignLeft
                    verticalAlignment: Text.AlignVCenter
                    renderType: Text.NativeRendering
                }
            }
        }
        Bar { view: list }

        // the second press of a double click on a line is not meant for what came
        MouseArea { anchors.fill: parent; visible: board.moving; acceptedButtons: Qt.AllButtons }
    }

    // ---- the title line -------------------------------------------------------------------------------------------------------------------------------

    property var gear: null              // the settings of what is shown
    readonly property var actions: (applet ?? home).plasmoid.contextualActions.filter(action => action && !action.isSeparator && action.visible && action !== gear)

    component Quiet: Push {
        iconSize: 16
        PlasmaComponents.ToolTip.text: text
        PlasmaComponents.ToolTip.visible: hovered && !down && !open
        PlasmaComponents.ToolTip.delay: Kirigami.Units.toolTipDelay
    }
    RowLayout {
        id: head
        x: 8
        y: 8
        width: parent.width - 16
        height: 36
        spacing: 0
        Quiet {
            visible: board.canGoBack
            text: i18ndc("plasma_applet_org.kde.plasma.systemtray", "@action:button", "Go Back")
            iconName: Application.layoutDirection === Qt.RightToLeft ? "go-next-symbolic" : "go-previous-symbolic"
            onClicked: board.goBack()
        }
        Title {
            id: title
            Layout.fillWidth: true
            Layout.leftMargin: board.canGoBack ? 4 : 10
            horizontalAlignment: Text.AlignLeft
            text: board.applet ? board.applet.plasmoid.title : board.home.words.hidden
        }
        Repeater {
            model: board.actions.filter(action => action.priority === PlasmaCore.Action.HighPriority)
            Quiet {
                required property var modelData
                text: String(modelData.text).replace(/&(?=\S)/g, "")
                iconName: modelData.icon.name
                enabled: modelData.enabled
                open: modelData.checkable && modelData.checked
                onClicked: modelData.trigger()
            }
        }
        Quiet {
            visible: board.gear?.visible ?? false
            enabled: board.gear?.enabled ?? false
            text: String(board.gear?.text ?? "").replace(/&(?=\S)/g, "")
            iconName: "configure"
            onClicked: board.gear.trigger()
        }
        Quiet {
            id: more
            text: i18nd("plasma_applet_org.kde.plasma.systemtray", "More actions")
            iconName: "view-more-symbolic"
            open: menu.status === Extras.Menu.Open
            Accessible.role: Accessible.ButtonMenu
            onClicked: menu.openRelative()
        }
    }
    Extras.Menu {
        id: menu
        visualParent: more
        placement: Extras.Menu.BottomPosedRightAlignedPopup
        Extras.MenuItem { id: line; separator: true; visible: extra.count > 0 }
        Extras.MenuItem {
            text: i18nd("plasma_applet_org.kde.plasma.systemtray", "Keep Open")
            icon: "window-pin"
            checkable: true
            checked: board.home.chosen.pin
            onClicked: board.home.chosen.pin = !board.home.chosen.pin
        }
    }
    Instantiator {
        id: extra
        model: board.actions.filter(action => action.priority === PlasmaCore.Action.NormalPriority)
        delegate: Extras.MenuItem { required property var modelData; action: modelData }
        onObjectAdded: (index, item) => menu.addMenuItem(item, line)
        onObjectRemoved: (index, item) => menu.removeMenuItem(item)
    }
}
