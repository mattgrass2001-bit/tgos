// The notices that came and stay until somebody has seen them. The clock's panel shows them, and the tray's bell where no such clock is; both ask here, so that they never say
// two different things. What is kept, for whom and for how long is up to KDE's service and to its settings.
pragma Singleton
import QtQuick
import org.kde.notificationmanager as Notices
import org.tgos.look

QtObject {
    id: store

    property var clocks: []              // those in a bar that show the list: the tray's bell hides while there is one
    signal looked                        // somebody opened the list
    signal cleared                       // and emptied it
    property QtObject at: null           // the bell or the clock whose list is open. While one is, the cards are off the screen: the list has the same notices
    readonly property bool open: at !== null
    onOpenChanged: Qt.callLater(count)

    // Those that have left the screen without anybody touching them since the list was last looked at. KDE's own number stops counting at the first one that is still on the screen
    property int unread: 0
    property int waiting: 0             // and those that have not been on the screen yet, because there is no room
    onWaitingChanged: Qt.callLater(count)
    readonly property int kept: list.count
    readonly property int running: list.activeJobsCount
    property int away: 0                 // copy jobs that go on and whose card somebody has put away, and how far they are
    property int percent: 0
    readonly property bool works: Notices.Server.valid
    readonly property bool quiet: Notices.Server.inhibited

    readonly property Notices.Settings settings: Notices.Settings {}
    readonly property Notices.Notifications list: Notices.Notifications {
        showExpired: true
        showDismissed: true
        showJobs: store.settings.jobsInNotifications
        sortMode: Notices.Notifications.SortByDate
        groupMode: Notices.Notifications.GroupApplicationsFlat
        groupLimit: 2
        expandUnread: true
        ignoreBlacklistDuringInhibition: true
        blacklistedDesktopEntries: store.settings.historyBlacklistedApplications
        blacklistedNotifyRcNames: store.settings.historyBlacklistedServices
        urgencies: Notices.Notifications.CriticalUrgency | Notices.Notifications.NormalUrgency | (store.settings.lowPriorityHistory ? Notices.Notifications.LowUrgency : 0)
    }

    function count(): void {
        const role = Notices.Notifications, rows = list.count, now = Date.now(), last = list.lastRead;
        // The clock was set back. What stood in the list then has been seen, and what comes from now on is news again, with the one that has just come
        if (last > now + 1000) {
            for (let i = 0; i < rows; ++i) {
                const at = list.index(i, 0), when = list.data(at, role.CreatedRole);
                if (when > now && when <= last) { list.setData(at, true, role.ReadRole) }
            }
            list.lastRead = new Date(now - 10000);
        }
        const since = list.lastRead;
        let found = 0, jobs = 0, sum = 0;
        for (let i = 0; i < rows && running > jobs; ++i) {
            const at = list.index(i, 0);
            if (!list.data(at, role.IsGroupRole) && list.data(at, role.TypeRole) === role.JobType && list.data(at, role.JobStateRole) !== role.JobStateStopped && list.data(at, role.DismissedRole)) {
                ++jobs;
                sum += list.data(at, role.PercentageRole) ?? 0;
            }
        }
        away = jobs;
        percent = jobs > 0 ? Math.round(sum / jobs) : 0;
        for (let i = 0; i < rows && found < 99; ++i) {
            const at = list.index(i, 0), updated = list.data(at, role.UpdatedRole), when = updated && !isNaN(updated) ? updated : list.data(at, role.CreatedRole);
            // all of them are asked: one that its program has brought up to date keeps its old place in the list
            if (when > since && !list.data(at, role.IsGroupRole) && !list.data(at, role.ReadRole) && (list.data(at, role.ExpiredRole) || list.data(at, role.WasAddedDuringInhibitionRole))) { ++found }
        }
        unread = open ? 0 : found + waiting;
    }
    readonly property Connections news: Connections {
        target: store.list
        function onCountChanged() { Qt.callLater(store.count) }          // also when something in one of them has changed
        function onLastReadChanged() { Qt.callLater(store.count) }
    }

    // The cards of the pop-ups, for KDE's `Globals`. Made here, because what makes them must live as long as `Globals` does: made by an item of a bar, they are gone when somebody
    // takes that bar away, and the next notice ends the whole desktop
    function deal(globals: var, card: url): void {
        if (String(globals.popupInstantiator.delegate?.url ?? "") === String(card)) {
            return;
        }
        const cards = Qt.createComponent(card, Component.PreferSynchronous, globals.popupInstantiator);
        if (cards.status === Component.Ready) {
            globals.popupWidth = Qt.binding(() => 356 * Fonts.grow);
            globals.popupEdgeDistance = 8;
            globals.popupSpacing = 8;
            globals.popupInstantiator.delegate = cards;
        } else {
            console.warn(cards.errorString());           // then KDE's own cards come, and no notice is lost
        }
    }
    // the clock on the screen where the notices come, or any other one
    function show(at: point): void {
        const clock = clocks.find(c => at.x >= c.on.x && at.x < c.on.x + c.on.width && at.y >= c.on.y && at.y < c.on.y + c.on.height) ?? clocks[0];
        if (clock) { clock.expanded = true }
    }
    function clear(): void { list.clear(Notices.Notifications.ClearExpired) }
    function empty(): void {             // by somebody who sees them all: also those that stay until they are closed
        cleared();
        clear();
    }
    function look(who: QtObject): void {
        at = who;
        looked();
    }
    function seen(who: QtObject): void {
        if (at === who) { at = null }
        list.lastRead = undefined;       // that is "now"
        list.collapseAllGroups();
    }
}
