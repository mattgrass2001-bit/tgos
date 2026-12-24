// The notices that came and stay until somebody has seen them. The clock's panel shows them, and the tray's bell where no such clock is; both ask here, so that they never say
// two different things. What is kept, for whom and for how long is up to KDE's service and to its settings.
pragma Singleton
import QtQuick
import org.kde.notificationmanager as Notices

QtObject {
    id: store

    property int places: 0               // how many clocks in a bar show the list: the tray's bell hides while there is one
    signal wanted                        // somebody asked to see the list

    readonly property int unread: Math.min(99, list.unreadNotificationsCount)
    readonly property int kept: list.count
    readonly property int running: list.activeJobsCount
    readonly property int percent: list.jobsPercentage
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

    function clear(): void { list.clear(Notices.Notifications.ClearExpired) }
    function seen(): void {
        list.lastRead = undefined;       // that is "now"
        list.collapseAllGroups();
    }
}
