// What has to be told on the TV too: urgent notices, which Plasma shows in small over everything, and TGOS's own, such as why a game closed. Everything else waits in the desktop's list.
import QtQuick
import org.kde.notificationmanager
import org.kde.plasma.workspace.dbus as DBus

Item {
    id: notices
    property bool front: false           // our screens are in front
    property var waiting: []             // [{id, urgent, title, text}], the oldest first
    property var held: null              // KWin's own question when programs did not close as the PC was to turn off, which needs a mouse on the desktop: {id, ways: what to answer it with, first the one that stops it}
    function go(on: bool): void { if (held) { all.invokeAction(held.id, held.ways[on ? 1 : 0]) } }
    function told(): void {
        const [it, ...rest] = waiting;
        waiting = rest;
        if (it?.urgent) {                // it stays in the corner of the screen until somebody closes it. (The model's own close() takes it out of the model only)
            DBus.SessionBus.asyncCall({ service: "org.freedesktop.Notifications", path: "/org/freedesktop/Notifications", iface: "org.freedesktop.Notifications", member: "CloseNotification", arguments: [new DBus.uint32(it.id)], signature: "(u)" });
        }
    }
    function plain(text: string): string {
        const named = { "&lt;": "<", "&gt;": ">", "&quot;": "\"", "&#39;": "'", "&apos;": "'", "&amp;": "&", "&nbsp;": " " };
        return text.replace(/<br\s*\/?>/gi, "\n").replace(/<[^>]*>/g, "").replace(/&(lt|gt|quot|#39|apos|amp|nbsp);/g, found => named[found]).trim();
    }

    WatchedNotificationsModel { id: all }
    // It signs up with Plasma once. When Plasma has ended and is back, nobody knows it there anymore. (A new one in its place would crash at the next notice)
    DBus.DBusServiceWatcher {
        busType: DBus.BusType.Session
        watchedService: "org.freedesktop.Notifications"
        onRegisteredChanged: if (registered) { DBus.SessionBus.asyncCall({ service: watchedService, path: "/org/freedesktop/Notifications", iface: "org.kde.NotificationManager", member: "RegisterWatcher", arguments: [], signature: "" }) }
    }
    Repeater {
        model: all
        Item {
            required property var model
            property int number: -1
            Component.onCompleted: {
                const urgent = model.urgency === Notifications.CriticalUrgency;
                number = model.notificationId;
                if (model.hints?.["x-kde-eventId"] === "cancellogout" && model.actionNames.length === 2) { notices.held = { id: number, ways: model.actionNames }; return }
                if (urgent || notices.front && ["org.tgos.Dashboard", "org.tgos.Warnings"].includes(model.desktopEntry)) { notices.waiting = notices.waiting.concat({ id: number, urgent: urgent, title: model.summary.trim(), text: notices.plain(model.body) }) }
            }
            Component.onDestruction: if (notices?.held?.id === number) { notices.held = null } else if (notices?.waiting.some(it => it.id === number)) { notices.waiting = notices.waiting.filter(it => it.id !== number) }     // whoever sent it took it back
        }
    }
}
