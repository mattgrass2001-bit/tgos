// The notices. As long as the desktop is there, only what has to be told on the TV too: urgent ones, which Plasma shows in small over everything, and TGOS's own, such as why a game closed.
// When console mode has the desktop's place, all programs send them here: an ordinary one is told in a line at the top when no game is in front, and waits in the menu.
import QtQuick
import org.kde.notificationmanager
import org.kde.plasma.workspace.dbus as DBus
import org.tgos.notices as Desktop

Item {
    id: notices
    property bool front: false           // our screens are in front
    property bool alone: false           // no desktop is there to take them
    property var kept: []                // [{id, title, text, from, icon, at: when, program, way: where a press leads, as on the desktop (Ways.qml of the look), or ""}], the newest first
    signal passing(var one)
    // False: there is nothing to open. A notice goes once somebody has opened what it is about, or has read it
    function open(it: var): bool {
        const [kind, name] = [it.way.split(" ")[0], it.way.slice(6)];
        if (kind === "default") { all.invokeDefaultAction(it.id); Desktop.Ways.expect(it.program) } else if (kind === "press") { all.invokeAction(it.id, name) } else if (!Desktop.Ways.go(it.way)) { return false }
        kept = kept.filter(n => n.id !== it.id);
        if (kind === "default" || kind === "press") { heard.triggered(); heard.id_ = it.id; heard.restart() } else { clear(it.id) }
        return true;
    }
    // KDE's part passes the press on a little later than it closes the notice, and a program forgets a notice that is closed
    Timer { id: heard; property int id_: -1; interval: 1000; onTriggered: { if (id_ >= 0) { notices.clear(id_) } id_ = -1 } }
    function clear(id: int): void {      // it stays in the corner of the desktop until somebody closes it. (The model's own close() takes it out of the model only)
        DBus.SessionBus.asyncCall({ service: "org.freedesktop.Notifications", path: "/org/freedesktop/Notifications", iface: "org.freedesktop.Notifications", member: "CloseNotification", arguments: [new DBus.uint32(id)], signature: "(u)" });
    }
    property var waiting: []             // [{id, urgent, title, text, icon}], the oldest first
    property var held: null              // KWin's own question when programs did not close as the PC was to turn off, which needs a mouse on the desktop: {id, ways: what to answer it with, first the one that stops it}
    function go(on: bool): void { if (held) { all.invokeAction(held.id, held.ways[on ? 1 : 0]) } }
    function told(): void {
        const [it, ...rest] = waiting;
        waiting = rest;
        if (it?.urgent) { clear(it.id) }
    }
    function plain(text: string): string {
        const named = { "&lt;": "<", "&gt;": ">", "&quot;": "\"", "&#39;": "'", "&apos;": "'", "&amp;": "&", "&nbsp;": " " };
        return text.replace(/<br\s*\/?>/gi, "\n").replace(/<[^>]*>/g, "").replace(/&(lt|gt|quot|#39|apos|amp|nbsp);/g, found => named[found]).trim();
    }

    WatchedNotificationsModel { id: all }
    // It signs up with Plasma once. When Plasma has ended and is back, nobody knows it there anymore. (A new one in its place would crash at the next notice)
    DBus.DBusServiceWatcher {
        busType: DBus.BusType.Session
        id: hands
        watchedService: "org.freedesktop.Notifications"
        onRegisteredChanged: if (registered) { DBus.SessionBus.asyncCall({ service: watchedService, path: "/org/freedesktop/Notifications", iface: "org.kde.NotificationManager", member: "RegisterWatcher", arguments: [], signature: "" }) }
    }
    // KDE's own part that takes them from the programs, the one that Plasma uses. When Plasma's comes back it takes the name from this one
    DBus.DBusServiceWatcher { id: desktop; busType: DBus.BusType.Session; watchedService: "org.kde.plasmashell" }
    Instantiator { active: notices.alone && !desktop.registered; delegate: Notifications { showNotifications: true; showJobs: false } }
    onAloneChanged: if (!alone) { kept = [] }
    // The same part also takes what Flatpaks send through the portal, under a name that Plasma asks for once, when it starts. So it is given back before that, and asked for again if no desktop came
    function portal(on: bool): void {
        const args = [new DBus.string("org.freedesktop.impl.portal.desktop.plasmanotify")];
        DBus.SessionBus.asyncCall({ service: "org.freedesktop.DBus", path: "/org/freedesktop/DBus", iface: "org.freedesktop.DBus", member: on ? "RequestName" : "ReleaseName", arguments: on ? args.concat(new DBus.uint32(4)) : args, signature: on ? "(su)" : "(s)" });
    }
    Repeater {
        model: all
        Item {
            required property var model
            property int number: -1
            Component.onCompleted: {
                const icon = model.image || model.iconName || model.applicationIconName || "";
                const urgent = model.urgency === Notifications.CriticalUrgency;
                number = model.notificationId;
                if (model.hints?.["x-kde-eventId"] === "cancellogout" && model.actionNames.length === 2) { notices.held = { id: number, ways: model.actionNames }; return }
                if (urgent || notices.front && ["org.tgos.Dashboard", "org.tgos.Warnings"].includes(model.desktopEntry)) { notices.waiting = notices.waiting.concat({ id: number, urgent: urgent, title: model.summary.trim(), text: notices.plain(model.body), icon: icon }) }
                else if (notices.alone) {
                    const title = notices.plain(model.summary ?? ""), text = notices.plain(model.body ?? ""), from = model.applicationName ?? "";
                    notices.kept = [{ id: number, title: title, text: text, from: from, icon: icon, at: Date.now(), program: model.desktopEntry ?? "", way: Desktop.Ways.to(model) }].concat(notices.kept).slice(0, 50);
                    if (notices.front) { notices.passing(notices.kept[0]) }
                }
            }
            Component.onDestruction: if (notices?.held?.id === number) { notices.held = null } else if (notices?.waiting.some(it => it.id === number)) { notices.waiting = notices.waiting.filter(it => it.id !== number) } else if (notices?.kept.some(it => it.id === number)) { notices.kept = notices.kept.filter(it => it.id !== number) }     // whoever sent it took it back
        }
    }
}
