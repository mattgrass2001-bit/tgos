// The notices that came and stay until somebody has seen them. The clock's panel shows them, and the tray's bell where no such clock is; both ask here, so that they never say
// two different things. What is kept, for whom and for how long is up to KDE's service and to its settings.
pragma Singleton
import QtQuick
import org.kde.notificationmanager as Notices

QtObject {
    id: store

    property int places: 0               // how many clocks in a bar show the list: the tray's bell hides while there is one
    signal wanted                        // somebody asked to see the list

    // Those that have left the screen without anybody touching them since the list was last looked at. KDE's own number stops counting at the first one that is still on the screen
    property int unread: 0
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
        const role = Notices.Notifications, since = list.lastRead, rows = list.count;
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
            if (when > since) {
                if (!list.data(at, role.IsGroupRole) && !list.data(at, role.ReadRole) && (list.data(at, role.ExpiredRole) || list.data(at, role.WasAddedDuringInhibitionRole))) { ++found }
            } else if (!list.data(at, role.IsInGroupRole)) {
                break;                   // the newest come first
            }
        }
        unread = found;
    }
    readonly property Connections news: Connections {
        target: store.list
        function onCountChanged() { Qt.callLater(store.count) }          // also when something in one of them has changed
        function onLastReadChanged() { Qt.callLater(store.count) }
    }

    function clear(): void { list.clear(Notices.Notifications.ClearExpired) }
    function seen(): void {
        list.lastRead = undefined;       // that is "now"
        list.collapseAllGroups();
    }
}
