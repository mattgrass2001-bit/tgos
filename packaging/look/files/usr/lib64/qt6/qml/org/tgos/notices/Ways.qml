// What a press on a notice opens. A program can say it itself, but almost none of the system's own notices does, and what a program offers is gone as soon as the program ends. Then a press
// opens the place that the notice is about, or the program that sent it. It changes nothing: a notice that asks something is answered with its buttons, and a wish that a program can write
// into its notice is one of the names below and never a command.
pragma Singleton
import QtQuick
import org.kde.kcmutils as Settings
import org.kde.notificationmanager as Notices
import org.kde.plasma.plasma5support as Plasma5Support
import org.kde.plasma.workspace.dbus as DBus
import org.kde.taskmanager as Tasks

QtObject {
    id: ways

    // By the name of the part that sends it, then the picture or the kind of its notice where one goes elsewhere. "settings" and "about" are pages of Settings and of About This PC, "page" is one
    // of TGOS Security, "press" is a button of the notice that only opens something, "usb" is whatever was plugged in last, and "" is nothing
    readonly property var places: ({
        "plasma_workspace/deviceAdded": "usb", "plasma_workspace/deviceRemoved": "", "plasma_workspace/video-display-add": "settings kcm_kscreen", "plasma_workspace/video-display-remove": "settings kcm_kscreen",
        "networkmanagement": "settings kcm_networkmanagement", "networkmanagement/CaptivePortal": "press 1",
        "freespacenotifier": "program org.kde.filelight", "freespacenotifier/freespacenotif": "press 1",
        "org.kde.kded.smart": "about kcm_disks", "org.kde.kded.inotify": "", "oom_notifier": "page problems",
        "bluedevil": "settings kcm_bluetooth", "kded_bolt": "settings kcm_bolt", "printmanager": "settings kcm_printer_manager", "kaccess": "settings kcm_access", "gdrive": "settings kcm_kaccounts",
        "powerdevil": "settings kcm_powerdevilprofilesconfig", "powerdevil/lowperipheralbattery": "about kcm_energyinfo",
        "kwin": "", "kwin/graphicsreset": "page problems", "kwin/xwaylandcrash": "page problems", "kwin/brokentabbox": "settings kcm_kwintabbox",
        "xdg-desktop-portal-kde": "settings kcm_app-permissions", "kdeconnect": "program org.kde.kdeconnect.app",
        "ksecretd": "", "kwrited": "", "plasma_applet_timer": "", "libnotificationmanager": "", "donationmessage": "", "spectacle": "",
        // without a name of their own: the daily update, the news of the base, and its word about disks from Windows
        "uupd": "page updates", "Announcements": "press see_more", "TGOS": "press opt2",
        // the hint "x-tgos-opens" of TGOS's own notices, which come from programs that have ended by the time somebody presses
        "x-tgos-opens/overview": "page overview", "x-tgos-opens/games": "page games", "x-tgos-opens/updates": "page updates", "x-tgos-opens/problems": "page problems",
        "x-tgos-opens/disks": "program org.gnome.DiskUtility", "x-tgos-opens/files": "program org.kde.dolphin", "x-tgos-opens/usb": "about kcm_usb", "x-tgos-opens/store": "program io.github.kolunmi.Bazaar", "x-tgos-opens/heroic": "program com.heroicgameslauncher.hgl"
    })
    // what tgos-newest-usb answers
    readonly property var plugged: ({
        "files": "program org.kde.dolphin", "controller": "settings kcm_gamecontroller", "sound": "settings kcm_pulseaudio", "keyboard": "settings kcm_keyboard", "mouse": "settings kcm_mouse",
        "printer": "settings kcm_printer_manager", "bluetooth": "settings kcm_bluetooth", "network": "settings kcm_networkmanagement", "other": "about kcm_usb"
    })
    // They send notices, and starting them shows nothing, or takes a new picture of the screen. KDE's model says whether a program has an entry in the menu, but not of one that uses KDE's own notices
    readonly property var windowless: ["org.kde.plasmashell", "org.kde.kded6", "org.kde.kiod6", "org.kde.klipper", "org.kde.krdpserver", "org.kde.ksecretd", "org.kde.kwalletd", "org.kde.baloorunner",
        "org.kde.kdeconnect.daemon", "org.kde.polkit-kde-authentication-agent-1", "org.kde.plasma.browser_integration.host", "org.freedesktop.impl.portal.desktop.kde", "org.kde.spectacle", "waydroid-container-restart"]

    // where a press leads, as "KIND WHAT", or "" for nowhere
    function to(note: var): string {
        if (note.hasDefaultAction) {
            return "default";
        }
        if (note.type === Notices.Notifications.JobType) {
            return result(note) || program(note);
        }
        const file = shown(String(note.urls?.[0] ?? ""));
        if (file) {
            return file;
        }
        const wish = "x-tgos-opens/" + note.hints?.["x-tgos-opens"], part = note.notifyRcName || (note.desktopEntry ? "" : note.applicationName), kind = note.hints?.["x-kde-eventId"];
        for (const name of [wish, `${part}/${note.iconName}`, `${part}/${kind}`, part]) {
            if (places.hasOwnProperty(name) && (!places[name].startsWith("press ") || note.actionNames?.includes(places[name].slice(6)))) {
                return places[name];
            }
        }
        return note.configurable ? program(note) : "";
    }
    function program(note: var): string { return note.desktopEntry && !windowless.includes(note.desktopEntry) ? "program " + note.desktopEntry : "" }
    // Copied, moved or downloaded: the folder, with the file marked in it. Also while it goes on: the file itself is only half there then, and "Open" is a button of its own later
    function result(note: var): string {
        const job = note.jobDetails, ended = note.jobState === Notices.Notifications.JobStateStopped, target = String(job?.destUrl ?? "");
        if (note.jobError || !target) {
            return "";
        }
        if (target.startsWith("trash:")) {
            return "folder trash:/";
        }
        const url = ended ? String(job.effectiveDestUrl) : target;
        return !/^(file|mtp|afc|smb|sftp|fish|nfs|webdavs?|kdeconnect|gdrive):[^?#]+$/.test(url) ? "" : (ended ? job.totalFiles === 1 : url === String(job.descriptionUrl)) ? "item " + url : "folder " + url;
    }
    // A picture or a video opens. Any other file could be a program: it is shown in its folder. An address that is no file could start one, and is left alone
    function shown(file: string): string {
        return !/^file:\/\/\/[^?#]+$/.test(file) ? "" : (/\.(png|jpe?g|webp|gif|avif|heic|jxl|bmp|tiff?|mp4|m4v|webm|mkv|mov)$/i.test(file) ? "file " : "item ") + file;
    }

    // false: there was nothing to open. A folder goes to Files by name: opened by its kind, one that is a file after all would be started
    function go(way: string): bool {
        const gap = way.indexOf(" "), what = way.slice(gap + 1);
        switch (gap < 0 ? way : way.slice(0, gap)) {
        case "settings": Settings.KCMLauncher.openSystemSettings(what); break;
        case "about": Settings.KCMLauncher.openInfoCenter(what); break;
        case "page": runner.connectSource("tgos-dashboard --page " + what); break;
        case "usb": runner.connectSource("/usr/libexec/tgos/tgos-newest-usb"); break;
        case "program": return start(what);
        case "file": return Qt.openUrlExternally(what);
        case "folder": files("ShowFolders", what); break;
        case "item": files("ShowItems", what); break;
        }
        return true;
    }
    function files(how: string, url: string): void {
        DBus.SessionBus.asyncCall({ service: "org.freedesktop.FileManager1", path: "/org/freedesktop/FileManager1", iface: "org.freedesktop.FileManager1", member: how, arguments: [[url], ""], signature: "(ass)" },
                                  () => {}, () => ways.start("org.kde.dolphin"));
    }
    readonly property var runner: Plasma5Support.DataSource {
        engine: "executable"
        onNewData: (source, data) => {
            disconnectSource(source);
            const said = String(data.stdout ?? "").trim();
            if (ways.plugged.hasOwnProperty(said)) { ways.go(ways.plugged[said]) }
        }
    }

    // The window of the program that was used last, or the program itself. The list of windows is made for the press: one more that is kept would have work with every window that changes
    function start(program: string): bool {
        const all = finder.createObject(ways, { launcherList: [`applications:${program}.desktop`] }), role = Tasks.AbstractTasksModel;
        let best, highest = -2;
        for (let i = 0; i < all.rowCount(); ++i) {
            const at = all.index(i, 0), order = all.data(at, role.IsLauncher) ? -1 : all.data(at, role.StackingOrder);
            if (all.data(at, role.AppId) === program && order > highest) {
                highest = order;
                best = at;
            }
        }
        if (best) { all.requestActivate(best) }
        all.destroy();
        return best !== undefined;
    }
    readonly property Component finder: Component { Tasks.TasksModel { groupMode: Tasks.TasksModel.GroupDisabled; sortMode: Tasks.TasksModel.SortDisabled } }
}
