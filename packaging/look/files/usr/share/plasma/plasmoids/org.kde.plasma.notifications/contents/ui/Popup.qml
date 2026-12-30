// One notice in the corner of the screen. KDE's `Globals` says when it comes, where it stands and which one is above it; the card, how it comes and how it makes room are here.
import QtQuick
import org.kde.kirigami as Kirigami
import org.kde.notificationmanager as Notices
import org.kde.taskmanager as Tasks
import org.tgos.notices
import plasma.applet.org.kde.plasma.notifications as Kde

QtObject {
    id: place

    required property int index
    required property var model
    required property string notificationId

    // `Globals` reads and writes these. The window follows them in its own time
    property real x: 0
    property real y: 0
    property bool visible: false
    // KDE's `Globals` puts a new one on the screen wherever there is a place, also over the bar, and asks whether there's room only when another one changes: so it's asked once more
    onVisibleChanged: if (visible) { count(false); Qt.callLater(() => Kde.Globals.positionPopups()) }
    // one that waits until there is room has no card, and the clock's bell says that there is more
    property bool waits: false
    function count(it: bool): void {
        if (it !== waits) {
            waits = it;
            Store.waiting += it ? 1 : -1;
        }
    }
    readonly property Timer waiting: Timer { interval: 500; running: !place.visible && !place.job; onTriggered: place.count(true) }
    Component.onDestruction: { count(false); if (system) { Ways.detected = Date.now() } }
    // a card that slides away from under a pointer that rests isn't told so
    property real before: 0
    onYChanged: {
        if (card.touched) { card.slid += before - y }
        before = y;
        if (still && there) { card.ready = false; awake.restart() }        // it moves to where another one was pressed: the second press of a slow double click isn't meant for it
    }

    readonly property real width: window.width
    readonly property real height: window.height
    onHeightChanged: Kde.Globals.positionPopups()       // here and not at the window: `Globals` reads this one, and it still has the old height while the window tells of the new one

    readonly property var settings: Kde.Globals.notificationSettings
    readonly property bool job: model.type === Notices.Notifications.JobType
    readonly property bool critical: model.urgency === Notices.Notifications.CriticalUrgency
    property bool lifted: false          // a game fills the screen, and somebody works on another one: the notice would lie behind the game
    // An urgent notice whose sender says that it can wait for the end of a game. It comes above everything, and after a while it has the place of any other notice: behind a program that fills
    // the screen, where it costs no frames, and in sight again when that ends or somebody leaves it. The window manager gives a window its place only when it comes, so it leaves and comes again.
    // A notice that somebody's files hang on doesn't say it, and stays above everything
    readonly property bool patient: critical && model.hints?.["x-tgos-steps-aside"] === true
    property bool seen: false
    property bool aside: false
    readonly property Timer seeing: Timer { interval: 15000; running: place.patient && place.there && !place.seen; onTriggered: { place.seen = true; place.step() } }
    readonly property Timer stepping: Timer { interval: 400 }
    readonly property Timer moved: Timer { interval: 300; onTriggered: place.step() }
    readonly property Connections windows: Connections {
        target: Kde.Globals.tasksModel
        enabled: place.patient && place.seen && !place.aside
        function onDataChanged() { place.moved.start() }
        function onRowsInserted() { place.moved.start() }
    }
    function step(): void {
        if (covered()) {
            aside = true;
            stepping.start();
        }
    }
    // The dial of a controller's center button (Holding.qml) leaves when console mode has a window, whose own ring goes on from there. It would lie over it, as every urgent notice does
    readonly property Connections opening: Connections {
        target: Kde.Globals.tasksModel
        enabled: place.held > 0
        function onRowsInserted(parent, first, last) {
            const tasks = Kde.Globals.tasksModel, ours = [...Array(last - first + 1).keys()].map(i => tasks.index(first + i, 0, parent));
            if (ours.some(at => tasks.data(at, Tasks.AbstractTasksModel.IsWindow) === true && tasks.data(at, Tasks.AbstractTasksModel.AppId) === "org.tgos.Console")) { place.leave() }
        }
    }
    // a program fills the screen that the notices are on
    function covered(): bool {
        const tasks = Kde.Globals.tasksModel, area = Kde.Globals.screenRect, middle = Qt.point(area.x + area.width / 2, area.y + area.height / 2);
        const full = window => {
            const screen = tasks.data(window, Tasks.AbstractTasksModel.ScreenGeometry);
            return tasks.data(window, Tasks.AbstractTasksModel.IsFullScreen) === true && tasks.data(window, Tasks.AbstractTasksModel.IsMinimized) !== true && screen !== undefined
                && middle.x > screen.x && middle.x < screen.x + screen.width && middle.y > screen.y && middle.y < screen.y + screen.height;
        };
        for (let i = 0; i < tasks.rowCount(); ++i) {
            const program = tasks.index(i, 0);
            if (tasks.rowCount(program) > 0 ? [...Array(tasks.rowCount(program)).keys()].some(n => full(tasks.index(n, 0, program))) : full(program)) { return true }
        }
        return false;
    }
    property var behind                  // the program's window, for a notice that has nothing else to open, and for a file that is dropped there

    // how long it stays: what the program asked for, else what the settings say, and longer when there is a file to drag. 0 is until somebody closes it
    readonly property int usual: settings.popupTimeout + (model.urls?.length > 0 ? 5000 : 0)
    readonly property bool putAway: job && !settings.permanentJobPopups && model.jobState !== Notices.Notifications.JobStateStopped
    readonly property int held: model.hints?.["x-tgos-hold"] ?? 0            // the dial of a controller's center button takes so long. KDE gives urgent notices no end, and this one has to go also when nobody takes it away
    readonly property int stays: held > 0 ? held + 4000 : model.timeout === -1 || putAway ? usual : model.timeout

    // The list is open, and this one is in it. The card leaves the screen, and one that stays until somebody closes it is back after the list.
    // What KDE's settings keep out of the list (NotificationFilterProxyModel) has only its card, which makes room for the list
    readonly property bool inList: !settings.historyBlacklistedApplications.includes(model.desktopEntry || (model.configurable || job ? "" : "@other")) && !settings.historyBlacklistedServices.includes(model.notifyRcName)
        && (model.urgency !== Notices.Notifications.LowUrgency || settings.lowPriorityHistory) && (!job || settings.jobsInNotifications)
    readonly property bool listed: Store.open && inList
    readonly property bool there: visible && !listed && !stepping.running

    property bool still: false           // it has its place: from now on it glides to a new one
    property real top: y
    property real shown: 0
    Behavior on top { enabled: place.still; NumberAnimation { duration: Kirigami.Units.longDuration; easing.type: Easing.OutCubic } }

    readonly property NumberAnimation coming: NumberAnimation { target: place; property: "shown"; from: 0; to: 1; duration: Kirigami.Units.longDuration; easing.type: Easing.OutCubic }
    readonly property Timer settled: Timer { interval: 1; onTriggered: place.still = true }
    readonly property Timer awake: Timer { interval: 500; onTriggered: card.ready = true }
    readonly property bool drive: model.hints?.["x-tgos-drive"] === true
    property bool system: false
    onThereChanged: {
        still = false;
        card.ready = false;
        if (there) {
            // "USB Device Detected" was at this place until a moment ago, and the notice of the drive follows it: a press was meant for a notice, not for a window below it
            card.ready = drive && Date.now() - Ways.detected < 500;
            system = !drive && card.way === "usb";
            shown = 0;
            coming.restart();
            settled.restart();
            awake.restart();
        }
    }

    function leave(): void {
        const at = Kde.Globals.popupNotificationsModel.index(index, 0);
        if (putAway) {
            model.dismissed = true;
        } else if (model.resident || (!model.transient && (model.hasDefaultAction || model.actionLabels?.length > 0 || model.configureActionLabel || model.hasReplyAction))) {
            model.expired = true;        // it leaves the screen, and what it offers can still be pressed in the list
        } else {
            Kde.Globals.popupNotificationsModel.expire(at);
        }
    }
    function open(): void { if (card.way === "" ? raise() : !card.go()) { opened() } }
    function opened(): void {
        const all = Kde.Globals.popupNotificationsModel;
        if (card.goesOn) {
            if (putAway || !job && !model.transient && (stays > 0 || card.lasts && inList)) { leave() }        // a question that is in no list would end with it
        } else if (model.resident) {
            model.expired = true;
        } else {
            all.close(all.index(index, 0));
        }
    }
    function raise(): bool {
        const tasks = Kde.Globals.tasksModel;
        let window = behind;
        if (!window?.valid) {
            return false;
        }
        if (tasks.data(window, Tasks.AbstractTasksModel.IsGroupParent)) {        // of several windows the one that was used last
            let highest = -1;
            for (let i = 0; i < tasks.rowCount(behind); ++i) {
                const order = tasks.data(tasks.index(i, 0, behind), Tasks.AbstractTasksModel.StackingOrder);
                if (order > highest) {
                    highest = order;
                    window = tasks.makePersistentModelIndex(behind.row, i);
                }
            }
        }
        tasks.requestActivate(window);
        return true;
    }

    property Kde.NotificationWindow window: Kde.NotificationWindow {
        id: window
        readonly property real most: Kde.Globals.screenRect.width - 2 * Kde.Globals.popupEdgeDistance
        visible: place.there
        x: Math.round(place.x - (Store.open ? width + Kde.Globals.popupSpacing : 0))       // beside the list, which is where the cards are
        y: Math.round(place.top + (1 - place.shown) * 10)
        width: Math.round(most > 0 ? Math.min(Kde.Globals.popupWidth, most) : Kde.Globals.popupWidth)
        height: Math.ceil(card.implicitHeight + 32)
        isCritical: !place.aside && (place.critical || place.lifted || (place.model.urgency === Notices.Notifications.NormalUrgency && !place.settings.inhibitNotificationsWhenFullscreen))
        takeFocus: card.answering

        mainItem: Item {
            // how long it stays, for somebody who has that switched on in KDE's settings
            Rectangle {
                id: left
                property real part: 0
                anchors { left: parent.left; bottom: parent.bottom; leftMargin: 16 - window.leftPadding; bottomMargin: -window.bottomPadding }
                visible: place.leaving.running && place.settings.showPopupTimeout
                width: Math.round((window.width - 32) * part)
                height: 2
                color: Kirigami.Theme.highlightColor
                NumberAnimation on part { running: left.visible; from: 1; to: 0; duration: place.leaving.interval }
            }
            Card {
                id: card
                readonly property int edge: 16 - window.topPadding
                x: edge
                y: edge
                width: window.width - 32
                bleed: 16
                room: Math.max(120, Math.min(320, Kde.Globals.screenRect.height * 0.4))
                note: place.model
                model: Kde.Globals.popupNotificationsModel
                row: place.index
                ready: false
                openable: way !== "" || place.behind !== undefined
                onOpened: place.open()
                onLeaves: if (place.model.resident) { place.model.expired = true } else { Kde.Globals.popupNotificationsModel.close(at) }
                onWantsKeyboard: Kde.Globals.plasmoid.forceActivateWindow(window)
                onTouchedChanged: if (touched) { place.model.read = true }
                LayoutMirroring.enabled: Application.layoutDirection === Qt.RightToLeft
                LayoutMirroring.childrenInherit: true

                // a file that is held over a notice opens its program, to be dropped there. Not the notice's own one
                DropArea {
                    anchors.fill: parent
                    onEntered: drag => { if ((place.model.hasDefaultAction || place.behind !== undefined) && !Kde.DragHelper.dragActive) { holding.restart() } else { drag.accepted = false } }
                    onExited: holding.stop()
                    onDropped: holding.stop()
                    Timer { id: holding; interval: 250; onTriggered: if (card.unsent) { place.raise() } else if (place.model.hasDefaultAction) { place.open() } else if (place.raise()) { place.opened() } }
                }
            }
        }
    }

    readonly property Timer leaving: Timer {
        interval: place.listed ? 1 : Math.max(1, place.stays)
        running: place.stays > 0 && (place.listed || (place.visible && (!card.touched || place.held > 0) && !holding.running)) && !(card.answering && (window.active || card.unsent))
        onTriggered: place.leave()
    }
    // what has changed is news again
    readonly property var changed: model.updated
    onChangedChanged: if (leaving.running) { leaving.restart() }

    // KDE makes room for a panel that is open. Its test for its own notices does not know ours: without this, a notice that somebody answers would push the others away
    readonly property Connections room: Connections {
        target: Kde.Globals
        function onObstructingDialogChanged() { if (Kde.Globals.obstructingDialog === window || Store.open) { Kde.Globals.obstructingDialog = null } }
    }
    onListedChanged: if (listed) { Kde.Globals.obstructingDialog = null }
    readonly property Connections emptied: Connections {
        target: Store
        function onCleared() {
            if (place.listed && place.model.closable && (!place.job || place.model.jobState === Notices.Notifications.JobStateStopped)) { Kde.Globals.popupNotificationsModel.close(Kde.Globals.popupNotificationsModel.index(place.index, 0)) }
        }
    }

    Component.onCompleted: {
        const all = Kde.Globals.popupNotificationsModel, tasks = Kde.Globals.tasksModel;
        if (Kde.Globals.inhibited) {
            model.wasAddedDuringInhibition = false;              // it is seen now, so it is not one of those that were missed
        }
        lifted = covered();
        if (!job && (model.desktopEntry || model.applicationName)) {
            if (model.desktopEntry && !model.notifyRcName) {                           // the settings list the programs that have sent something
                settings.registerKnownApplication(model.desktopEntry);
                settings.save();
            }
            for (let i = 0; i < tasks.rowCount() && !model.hasDefaultAction; ++i) {
                const program = tasks.index(i, 0);
                // AppId has no ".desktop", and KDE's own notices compare it with one: there no window is ever found. A program that doesn't say which one it is has at least a name
                if (model.desktopEntry ? tasks.data(program, Tasks.AbstractTasksModel.AppId) === model.desktopEntry
                                       : String(tasks.data(program, Tasks.AbstractTasksModel.AppName)).toLowerCase() === model.applicationName.toLowerCase()) {
                    behind = tasks.makePersistentModelIndex(i);
                    break;
                }
            }
        }
        all.stopTimeout(all.index(index, 0));                    // the time is counted here now
    }
}
