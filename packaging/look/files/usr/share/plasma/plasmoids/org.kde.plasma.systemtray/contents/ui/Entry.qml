// One thing with a sign: a part of Plasma, a program, or a Flatpak that runs without a window. In the bar it is the sign alone, behind the arrow a line with its name.
// main.qml says where it stands (`place`, `rank`); what it does when it is pressed goes to KDE's program.
import QtQuick
import org.kde.kirigami as Kirigami
import org.kde.plasma.core as PlasmaCore
import org.kde.plasma.extras as Extras
import org.kde.plasma.plasmoid
import org.tgos.look

PlasmaCore.ToolTipArea {
    id: entry

    required property var model
    required property int index
    required property var home

    property string place
    property int rank: 0
    property bool steady: false          // it has its place: from now on it glides to a new one
    property double since: 0
    property real there: 1

    readonly property string kind: model?.itemType ?? ""
    readonly property string key: model?.itemId ?? ""
    readonly property Item applet: kind === "Plasmoid" ? model?.applet ?? null : null
    readonly property bool bare: applet !== null && applet.preferredRepresentation !== null && applet.preferredRepresentation === applet.fullRepresentation     // it has no pop-up: all of it is its sign
    readonly property bool program: kind === "StatusNotifier"
    readonly property bool whole: program ? Boolean(key || model?.Icon || model?.IconName || model?.Title) : kind !== "Plasmoid" || applet !== null        // a program tells its name a moment after it has come
    readonly property int status: model?.status ?? 0
    readonly property int should: model?.effectiveStatus ?? 0
    readonly property bool calls: status === PlasmaCore.Types.NeedsAttentionStatus || status === PlasmaCore.Types.RequiresAttentionStatus
    readonly property bool line: place === "list"
    readonly property bool open: home.open && applet !== null && home.current === applet

    readonly property string name: applet ? applet.plasmoid.title : program ? model?.Title || model?.ToolTipTitle || key : model?.name ?? ""
    readonly property string says: applet ? applet.toolTipMainText : program ? model?.ToolTipTitle || name : name
    readonly property string about: applet ? applet.toolTipSubText : program ? model?.ToolTipSubTitle ?? "" : model?.message ?? ""

    onStatusChanged: home.arrangeSoon()
    onShouldChanged: home.arrangeSoon()
    onWholeChanged: home.arrangeSoon()

    function put(where: string, number: int, comes: bool): void {
        if (place !== where) {
            steady = false;
            place = where;
            if (comes && where === "bar") { coming.restart() }
        }
        rank = number;
    }
    NumberAnimation { id: coming; target: entry; property: "there"; from: 0; to: 1; duration: Kirigami.Units.longDuration; easing.type: Easing.OutCubic }

    // ---- where it stands ----------------------------------------------------------------------------------------------------------------------------

    parent: place === "bar" ? home.bar : place === "list" ? home.board.lines : null
    visible: place !== ""
    opacity: there
    // in the bar it is counted from the arrow: the signs between a new one and the arrow then stay where they are
    readonly property int columns: line ? home.board.columns : home.rows
    property real along: line ? Math.floor(rank / columns) * 42 : home.start + (Math.ceil(home.signs.length / columns) - 1 - Math.floor(rank / columns)) * home.cell
    Behavior on along { enabled: entry.steady && home.settled; NumberAnimation { duration: Kirigami.Units.longDuration; easing.type: Easing.OutCubic } }
    readonly property real across: (home.upright ? home.width : home.height) / home.rows
    readonly property real wide: line && parent ? (parent.width - (columns - 1) * 2) / columns : 0
    readonly property bool mirrored: Application.layoutDirection === Qt.RightToLeft

    x: line ? (mirrored ? columns - 1 - rank % columns : rank % columns) * (wide + 2) : home.upright ? rank % columns * across : home.turned ? along : home.width - along - width
    y: line ? along : !home.upright ? rank % columns * across : home.turned ? along : home.height - along - height
    width: line ? wide : home.upright ? across : home.cell
    height: line ? 40 : home.upright ? home.cell : across

    // ---- what it says -------------------------------------------------------------------------------------------------------------------------------

    location: line && Plasmoid.location !== PlasmaCore.Types.LeftEdge ? PlasmaCore.Types.RightEdge : Plasmoid.location          // beside a line, not over the next one
    active: !open && (!line || mainText !== "" || subText !== "")
    mainText: !line || word.truncated || says !== name ? says : ""
    subText: about
    textFormat: applet ? applet.toolTipTextFormat : program ? Text.AutoText : Text.PlainText
    mainItem: applet?.toolTipItem ?? null

    activeFocusOnTab: true
    Accessible.role: Accessible.Button
    Accessible.name: name
    Accessible.description: [says === name ? "" : says, about].filter(t => t).join(", ")
    Accessible.onPressAction: act()
    Keys.onReturnPressed: act()
    Keys.onEnterPressed: act()
    Keys.onSpacePressed: act()
    Keys.onMenuPressed: menu(width / 2, height / 2)

    // ---- what it does -------------------------------------------------------------------------------------------------------------------------------

    function at(x: real, y: real): point { return Plasmoid.popupPosition(entry, x, y) }
    function row(): var {                                            // where KDE's list of Flatpaks has it: that list opens and quits them
        let place = Plasmoid.systemTrayModel.sourceModel.index(index, 0);
        while (place.model?.mapToSource) { place = place.model.mapToSource(place) }
        return place;
    }
    function act(x = width / 2, y = height / 2): void {
        if (applet) {
            applet.plasmoid.activated();
        } else if (program && model.ItemIsMenu) {
            menu(x, y);
        } else if (program) {
            Plasmoid.activate(model.DataEngineSource, at(x, y), entry);
        } else {
            const place = row();
            place.model.openBackgroundApp(place);
        }
    }
    function menu(x: real, y: real): void {
        hideImmediately();
        if (applet) {
            Plasmoid.showPlasmoidMenu(applet, 0, line ? applet.height : 0);
        } else if (program) {
            Plasmoid.openContextMenu(model.DataEngineSource, at(x, y), entry);
        } else {
            quit = quit ?? quitMenu.createObject(entry);
            quit.openRelative();
        }
    }
    property Extras.Menu quit: null      // only a Flatpak needs it
    Component {
        id: quitMenu
        Extras.Menu {
            visualParent: entry
            placement: entry.line || Plasmoid.location === PlasmaCore.Types.TopEdge ? Extras.Menu.BottomPosedLeftAlignedPopup : Plasmoid.location === PlasmaCore.Types.LeftEdge ? Extras.Menu.RightPosedTopAlignedPopup
                       : Plasmoid.location === PlasmaCore.Types.RightEdge ? Extras.Menu.LeftPosedTopAlignedPopup : Extras.Menu.TopPosedLeftAlignedPopup
            Extras.MenuItem {
                text: entry.home.words.quit.replace("%1", () => entry.name)
                icon: "application-exit"
                onClicked: { const place = entry.row(); place.model.stopBackgroundApp(place) }
            }
        }
    }

    // A part of Plasma has its own way to be pressed: some switch something, or do more with the wheel. In the bar the pointer reaches it by itself; beside its sign and in a line
    // it gets what the line got
    function face(): MouseArea {
        const shown = applet?.compactRepresentationItem ?? applet?.fullRepresentationItem ?? null;
        if (shown instanceof MouseArea) {
            return shown;
        }
        return [...(shown?.children ?? [])].find(item => item instanceof MouseArea && item.enabled && item.width >= shown.width && item.height >= shown.height) ?? null;
    }

    HoverHandler { id: over }
    PointHandler { id: finger; acceptedButtons: Qt.LeftButton | Qt.MiddleButton }

    MouseArea {
        anchors.fill: parent
        z: entry.line ? 1 : 0
        acceptedButtons: Qt.AllButtons
        onPressed: mouse => {
            entry.hideImmediately();
            if (entry.applet && mouse.button === Qt.RightButton) {
                entry.menu(mouse.x, mouse.y);                       // a program's menu waits for the release: an old one takes the release for a choice
            } else if (entry.applet) {
                entry.face()?.onPressed(mouse);
            }
        }
        onClicked: mouse => {
            const face = entry.face();
            if (mouse.button === Qt.RightButton) {
                if (!entry.applet) { entry.menu(mouse.x, mouse.y) }
            } else if (face) {
                face.clicked(mouse);
            } else if (mouse.button === Qt.LeftButton) {
                entry.act(mouse.x, mouse.y);
            } else if (mouse.button === Qt.MiddleButton && entry.program) {
                Plasmoid.secondaryActivate(entry.model.DataEngineSource, entry.at(mouse.x, mouse.y));
            }
        }
        onPressAndHold: mouse => { if (mouse.button === Qt.LeftButton) { entry.menu(mouse.x, mouse.y) } }
        onWheel: wheel => {
            if (entry.line && entry.home.board.scrolls) {
                wheel.accepted = false;
            } else if (entry.program) {
                if (wheel.angleDelta.y !== 0) { Plasmoid.scroll(entry.model.DataEngineSource, wheel.angleDelta.y, "vertical") }
                if (wheel.angleDelta.x !== 0) { Plasmoid.scroll(entry.model.DataEngineSource, wheel.angleDelta.x, "horizontal") }
            } else {
                entry.face()?.wheel(wheel);
            }
        }
    }

    // ---- what is seen -------------------------------------------------------------------------------------------------------------------------------

    Press {
        anchors.centerIn: parent
        width: entry.line ? parent.width : parent.width - (entry.home.upright ? 8 : 2)
        height: entry.line ? parent.height : parent.height - (entry.home.upright ? 2 : 8)
        radius: entry.line ? 8 : 12
        hovered: over.hovered || entry.open
        pressed: finger.active
        chosen: entry.activeFocus
    }

    Item {
        id: seat
        readonly property int size: entry.line ? 22 : entry.home.size
        x: entry.line ? (entry.mirrored ? parent.width - width - 10 : 10) : (parent.width - width) / 2
        y: (parent.height - height) / 2
        // as high as the bar, so that the pointer reaches a part of Plasma at the edge of the screen too
        width: !entry.line && entry.home.upright ? parent.width : size
        height: entry.line || entry.home.upright ? size : parent.height
        scale: finger.active ? 0.92 : 1
        Behavior on scale { NumberAnimation { duration: finger.active ? Kirigami.Units.shortDuration / 2 : Kirigami.Units.longDuration; easing.type: Easing.OutCubic } }

        Kirigami.Icon {
            id: sign
            anchors.centerIn: parent
            width: seat.size
            height: seat.size
            visible: entry.applet === null
            animated: false
            // IBus draws the letters of the language itself, in one color for a light and a dark bar
            isMask: entry.key === "ibus-ui-gtk3" && !entry.model?.IconName
            color: isMask ? Kirigami.Theme.textColor : "transparent"
            source: entry.program ? (entry.status === PlasmaCore.Types.NeedsAttentionStatus && (entry.model?.AttentionIcon || entry.model?.AttentionIconName)) || entry.model?.Icon || entry.model?.IconName || "" : entry.model?.icon ?? ""
        }
        Kirigami.Icon { anchors.centerIn: parent; width: seat.size; height: seat.size; visible: sign.visible && !sign.valid; source: "window-symbolic" }     // it has no sign, or one that nobody knows
        Busy {
            anchors.centerIn: parent
            width: seat.size
            height: seat.size
            visible: entry.applet?.plasmoid.busy ?? false
        }
        Item {
            anchors.centerIn: parent
            width: seat.size
            height: seat.size
            z: 1
            Mark { on: entry.calls }
        }
    }
    Text {
        id: word
        anchors { left: parent.left; leftMargin: 44; right: parent.right; rightMargin: 10; verticalCenter: parent.verticalCenter }
        visible: entry.line
        text: entry.name
        textFormat: Text.PlainText
        elide: Text.ElideRight
        color: Kirigami.Theme.textColor
        font: Kirigami.Theme.defaultFont
        horizontalAlignment: Text.AlignLeft
        renderType: Text.NativeRendering
    }

    // ---- a part of Plasma stands in the seat ----------------------------------------------------------------------------------------------------------

    onAppletChanged: {
        if (applet) {
            applet.parent = seat;
            applet.anchors.fill = undefined;
            applet.anchors.centerIn = seat;
            applet.width = Qt.binding(() => bare ? seat.size : seat.width);
            applet.height = Qt.binding(() => bare ? seat.size : seat.height);
            applet.visible = true;
            if (!home.inBar && !applet.preferredRepresentation) { applet.preferredRepresentation = applet.compactRepresentation }      // on the desktop Plasma would put all of it in the size of a sign
            home.board.keep(applet.fullRepresentationItem);
        }
        home.arrangeSoon();
    }
    Connections {
        target: entry.applet
        function onExpandedChanged() { entry.home.changed(entry.applet) }
        function onFullRepresentationItemChanged() { entry.home.board.keep(entry.applet.fullRepresentationItem) }
    }
    // Applets come and go. A Binding that gives a value back keeps the applet's own one, and Qt 6.12 writes to that applet after it is gone: the bar crashed at the second media player (KI-479)
    Binding { target: entry.applet; when: entry.applet !== null; property: "opacity"; value: entry.applet?.plasmoid.busy ? 0 : 1; restoreMode: Binding.RestoreNone }
    Binding { target: entry.applet; when: entry.applet !== null; property: "hideOnWindowDeactivate"; value: !Plasmoid.configuration.pin; restoreMode: Binding.RestoreNone }
    readonly property Item inside: applet?.compactRepresentationItem ?? null
    onInsideChanged: if (inside) { inside.activeFocusOnTab = false }          // the tray's place takes the Tab key, not the sign in it
}
