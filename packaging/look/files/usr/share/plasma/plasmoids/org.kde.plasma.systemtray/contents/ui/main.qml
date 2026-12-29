// The signs of programs that run in the background and of parts of Plasma, and one pop-up for what they have to show and for the hidden ones. KDE's program behind this file
// (X-Plasma-RootPath) keeps the list, talks to the programs and opens their menus; how it looks and moves is here. The folder has the name of KDE's tray and stands before it:
// the settings of an account are the same, and a version without the look has KDE's tray again.
import QtQuick
import QtQuick.Layouts
import org.kde.kirigami as Kirigami
import org.kde.plasma.core as PlasmaCore
import org.kde.plasma.plasmoid
import "words.js" as Words

ContainmentItem {
    id: tray

    readonly property var words: Words.of(Qt.locale().name, (domain, context, text) => context ? i18ndc(domain, context, text, "%1") : i18nd(domain, text))
    readonly property var chosen: Plasmoid.configuration
    readonly property bool upright: Plasmoid.formFactor === PlasmaCore.Types.Vertical
    readonly property bool inBar: upright || Plasmoid.formFactor === PlasmaCore.Types.Horizontal
    readonly property real letters: Math.max(1, Kirigami.Theme.defaultFont.pointSize / 10)
    readonly property int room: Screen.height > 0 ? Screen.height - 90 : 600         // what the bar leaves for the pop-up

    // ---- the bar ----------------------------------------------------------------------------------------------------------------------------------

    readonly property int thick: upright ? width : height
    readonly property int size: chosen.scaleIconsToFit ? Math.max(16, Kirigami.Units.iconSizes.roundedIconSize(thick - 12)) : thick >= 40 ? 22 : 16
    readonly property int cell: size + 6 + 4 * chosen.iconSpacing
    readonly property int fits: chosen.scaleIconsToFit ? 1 : Math.max(1, Math.floor(thick / 36))         // rows, or columns in an upright bar
    readonly property int rows: Math.max(1, Math.min(fits, signs.length))
    // they leave most of the bar to the programs, and less when somebody wants to see them all. What is too much goes behind the arrow
    readonly property int most: inBar && Window.window ? fits * Math.max(4, Math.floor((upright ? Window.height : Window.width) * (chosen.showAllItems ? 0.6 : 0.3) / cell)) : 1000
    readonly property bool turned: !upright && (Application.layoutDirection === Qt.RightToLeft) !== chosen.reverseIconOrder || upright && chosen.reverseIconOrder

    readonly property int start: lines.length > 0 ? cell : 0                                              // the arrow's place
    readonly property int wanted: start + Math.ceil(signs.length / rows) * cell
    property real length: Math.max(4, wanted)
    Behavior on length { enabled: tray.settled; NumberAnimation { duration: Kirigami.Units.longDuration; easing.type: Easing.OutCubic } }

    Layout.minimumWidth: upright ? 0 : length
    Layout.preferredWidth: upright ? -1 : length
    Layout.maximumWidth: upright ? Infinity : length
    Layout.minimumHeight: upright ? length : 0
    Layout.preferredHeight: upright ? length : -1
    Layout.maximumHeight: upright ? length : Infinity
    LayoutMirroring.enabled: Application.layoutDirection === Qt.RightToLeft
    LayoutMirroring.childrenInherit: true

    // ---- which sign stands where ------------------------------------------------------------------------------------------------------------------

    property var signs: []               // in the bar, in their order. An empty place is one that is held for a moment
    property var lines: []               // behind the arrow
    readonly property bool calls: lines.some(entry => entry?.calls)
    property bool settled: false         // when the bar has just come, nothing glides to its place
    Timer { interval: 1500; running: true; onTriggered: tray.settled = true }

    // one of everything that has a sign, wherever it stands: it keeps its state when it goes from the bar behind the arrow. They are made from the list that KDE has not sorted yet:
    // in the sorted one a new program makes every sign into its neighbor
    Instantiator {
        id: all
        active: false                    // the parts of Plasma need this file to be whole before they are made
        model: Plasmoid.systemTrayModel.sourceModel
        delegate: Entry { home: tray }
        onObjectAdded: tray.arrangeSoon()
        onObjectRemoved: (index, entry) => tray.gone(entry)
    }
    Component.onCompleted: all.active = true
    Connections { target: Plasmoid.systemTrayModel; function onLayoutChanged() { tray.arrangeSoon() } }

    function arrangeSoon(): void { Qt.callLater(arrange) }
    onMostChanged: arrangeSoon()
    onOpenChanged: arrangeSoon()
    Timer { id: again; interval: 2000; onTriggered: tray.arrange() }

    // a program that turns its sign on and off keeps its place in between: the others would jump to and fro
    property var went: ({})              // when the sign with this name was taken away
    property var restless: ({})          // and when it came back soon after that
    property var held: []
    function gone(entry: var): void {
        const now = Date.now();
        if (entry?.place === "bar") {
            if (now - restless[entry.key] < 10000) { held.push({ key: entry.key, rank: entry.rank, until: now + 1900 }) }
            went[entry.key] = now;
        }
        if (open && !current) { board.turn() }
        signs = signs.map(other => other === entry ? null : other);
        lines = lines.filter(other => other !== entry);
        arrangeSoon();
    }

    function placeOf(entry: var, now: double): string {
        const should = entry.model.effectiveStatus;
        if (!entry.whole) {
            return "";
        }
        if (open && entry.place !== "") {
            return entry.place;                              // nothing changes its place while somebody looks
        }
        if (should === PlasmaCore.Types.ActiveStatus) {
            entry.since = 0;
            return "bar";
        }
        if (should !== PlasmaCore.Types.PassiveStatus) {
            return "";
        }
        // it says of itself that it is no longer needed: a moment later is soon enough, it may think again
        if (entry.place === "bar" && settled && entry.model.status === PlasmaCore.Types.PassiveStatus) {
            entry.since = entry.since || now;
            if (now - entry.since < 1900) {
                again.restart();
                return "bar";
            }
        }
        entry.since = 0;
        return "list";
    }
    function arrange(): void {
        const now = Date.now(), place = new Map(), order = Plasmoid.systemTrayModel;
        let bar = [], list = [];
        for (let i = 0; i < order.rowCount(); ++i) {
            const entry = all.objectAt(order.mapToSource(order.index(i, 0)).row);
            if (entry) {
                place.set(entry, placeOf(entry, now));
                (place.get(entry) === "bar" ? bar : place.get(entry) === "list" ? list : []).push(entry);
            }
        }
        if (bar.length > most && !open) {
            const weight = entry => entry.calls ? 0 : chosen.shownItems.includes(entry.key) ? 1 : 2;
            const stay = new Set(bar.map((entry, i) => ({ entry, i })).sort((a, b) => weight(a.entry) - weight(b.entry) || a.i - b.i).slice(0, most).map(x => x.entry));
            list = [...bar.filter(entry => !stay.has(entry)), ...list];
            bar = bar.filter(entry => stay.has(entry));
        }
        if (open) {                                          // a line that comes now stands below the others, not under the pointer
            list = [...lines.filter(entry => list.includes(entry)), ...list.filter(entry => !lines.includes(entry))];
        }
        held = held.filter(gap => gap.until > now && !bar.some(entry => entry.key === gap.key));
        if (held.length > 0) {
            held.forEach(gap => bar.splice(gap.rank, 0, null));
            again.restart();
        }
        for (const [entries, name] of [[bar, "bar"], [list, "list"]]) {
            entries.forEach((entry, i) => {
                if (entry) {
                    const soon = now - went[entry.key] < 3000;
                    if (entry.place !== name && soon) { restless[entry.key] = now }
                    entry.put(name, i, settled && !open && !soon);
                }
            });
        }
        for (const entry of place.keys()) {
            if (place.get(entry) === "") { entry.put("", 0, false) }
        }
        if (open && !current && list.length !== lines.length) { board.turn() }
        signs = bar;
        lines = list;
        const here = [...bar.filter(entry => entry), arrow];     // the Tab key goes through them in this order
        for (let i = 1; i < here.length; ++i) { Plasmoid.stackItemAfter(here[i], here[i - 1]) }
        for (let i = 1; i < list.length; ++i) { Plasmoid.stackItemAfter(list[i], list[i - 1]) }
        Qt.callLater(rest);
    }
    function rest(): void { for (const entry of [...signs, ...lines]) { if (entry) { entry.steady = true } } }

    // ---- the pop-up: whose content it shows ---------------------------------------------------------------------------------------------------------

    property bool open: false
    property Item current: null          // nothing: the hidden ones
    property bool deeper: false          // it was opened from the hidden ones, and there is a way back
    // a bar that hides itself stays as long as this says so
    Plasmoid.status: open ? PlasmaCore.Types.RequiresAttentionStatus : PlasmaCore.Types.PassiveStatus

    function show(item: Item): void {
        const before = current;
        deeper = item !== null && open && (before === null || deeper && item === before);
        board.go(item, open);
        current = item;
        if (before && before !== item) { before.expanded = false }
        open = true;
    }
    function back(): void { show(null) }
    function close(): void {
        const before = current;
        open = false;
        if (before) { before.expanded = false }
    }
    // a part of Plasma was opened or closed: by its sign, by its shortcut, or by itself
    function changed(item: Item): void {
        if (item.expanded) {
            if (item.fullRepresentationItem && item.preferredRepresentation !== item.fullRepresentation) { show(item) }
        } else if (open && item === current) {
            close();
        }
    }

    Connections {
        target: Plasmoid
        function onActivated() { if (tray.open) { tray.close() } else { tray.show(null) } }                // the tray's own shortcut
        // its item can be gone already, and then only the empty sheet says that something was shown
        function onAppletRemoved(applet) { if (tray.open && (tray.current ? !tray.current.plasmoid || tray.current.plasmoid === applet : board.sheet !== null)) { tray.close() } }
    }

    // a part of Plasma that somebody drags here from the list of widgets
    DropArea {
        anchors.fill: parent
        keys: ["text/x-plasmoidservicename"]
        readonly property string format: "text/x-plasmoidservicename"
        onEntered: drag => { drag.accepted = Plasmoid.isSystemTrayApplet(drag.getDataAsString(format)) }
        onDropped: drop => {
            const name = drop.getDataAsString(format), items = tray.chosen.extraItems;
            if (Plasmoid.isSystemTrayApplet(name) && !items.includes(name)) { tray.chosen.extraItems = [...items, name] }
        }
    }
    MouseArea { anchors.fill: parent; acceptedButtons: Qt.NoButton; onWheel: wheel => wheel.accepted = true }     // it would change the desktop behind the bar

    property alias bar: shelf
    property alias board: page
    Item { id: shelf; anchors.fill: parent }
    Arrow { id: arrow; home: tray }

    Timer { id: hidden; interval: 100; onTriggered: if (!popup.visible) { tray.close() } }       // a press on the sign that opened it closes it: later than that press

    // without its `appletInterface`: with one, Plasma opens it in the size that KDE's tray was once pulled to, and not as high as what is in it
    PlasmaCore.AppletPopup {
        id: popup
        objectName: "popupWindow"        // KDE's notices make room for what has this name
        visualParent: tray
        visible: tray.open
        hideOnWindowDeactivate: !tray.chosen.pin
        popupDirection: Plasmoid.location === PlasmaCore.Types.TopEdge ? Qt.BottomEdge : Plasmoid.location === PlasmaCore.Types.LeftEdge ? Qt.RightEdge : Plasmoid.location === PlasmaCore.Types.RightEdge ? Qt.LeftEdge : Qt.TopEdge
        floating: Plasmoid.location === PlasmaCore.Types.Floating
        removeBorderStrategy: floating ? PlasmaCore.AppletPopup.AtScreenEdges : PlasmaCore.AppletPopup.AtScreenEdges | PlasmaCore.AppletPopup.AtPanelEdges
        backgroundHints: (Plasmoid.containmentDisplayHints & PlasmaCore.Types.ContainmentPrefersOpaqueBackground) ? PlasmaCore.AppletPopup.SolidBackground : PlasmaCore.AppletPopup.StandardBackground
        margin: (Plasmoid.containmentDisplayHints & PlasmaCore.Types.ContainmentPrefersFloatingApplets) ? 8 : 0
        Behavior on margin { NumberAnimation { duration: Kirigami.Units.veryLongDuration; easing.type: Easing.OutCubic } }
        onVisibleChanged: {
            if (visible) {
                requestActivate();
                board.takeKeyboard();
            } else {
                hidden.restart();
            }
        }
        mainItem: Board { id: page; home: tray }
    }
}
