// Something was just plugged in. A notice says so, in the corner where all notices come, and a press on it opens it: on the screen and later in the list behind the clock. It takes the place of
// the system's own one, which only knows that it is a USB device. The panel never opens by itself: the window manager gives a panel the keyboard as soon as it opens, and somebody who plays
// or writes keeps it.
import QtQuick
import org.kde.plasma.plasmoid
import org.kde.plasma.workspace.dbus as DBus
import org.tgos.notices

QtObject {
    id: came
    required property var owner
    property var numbers: ({})           // of the notices, by what each one is about
    property string pressed: ""          // what is being opened after a press

    // With a second screen there can be a second tray: one of them tells
    readonly property bool mine: Ways.drives === came
    Component.onCompleted: if (!Ways.drives) { Ways.drives = came }

    // The line of the panel knows how each one is opened, and when it has to wait. These are in no window. When KDE sorts its list, a line is about another one from then on
    readonly property Instantiator lines: Instantiator {
        model: came.owner.devices
        delegate: Drive {
            required property var model
            readonly property string udi: model.deviceUdi ?? ""
            device: model
            onHereChanged: Qt.callLater(came.tidy)
            onOpened: if (came.pressed === udi) {
                came.pressed = "";
                Ways.bring("org.kde.dolphin");
            }
            onEnded: well => {
                if (came.pressed === udi && !well) {
                    came.pressed = "";
                    came.owner.tell(false);
                    came.owner.expanded = true;                      // it says why
                }
            }
        }
        onObjectRemoved: Qt.callLater(came.tidy)
    }
    function here(): var { return [...Array(lines.count).keys()].map(i => lines.objectAt(i)).filter(l => l?.here) }
    function line(udi: string): var { return here().find(l => l.udi === udi) }

    // its name comes a moment after it, and a stick with several parts reports one after the other
    property var fresh: []
    function add(udi: string): void {
        if (!Ways.drives) { Ways.drives = came }
        if (mine) {
            fresh = [...fresh, udi];
            soon.restart();
            if (owner.chosen.popupOnNewDevice) { owner.devices.dismissUsbDeviceAddedNotification() }
        }
    }
    readonly property Timer soon: Timer {
        interval: 250
        onTriggered: {
            const all = came.fresh;
            came.fresh = [];
            all.forEach(udi => came.tell(udi));
        }
    }
    function tell(udi: string): void {
        const one = line(udi);
        if (!one) {
            return;                      // pulled out again
        }
        if (wish.running && on(wish.disk, udi)) {
            wish.stop();
            open(udi);
        } else if (owner.chosen.popupOnNewDevice && !owner.expanded) {
            // as the notice that it replaces: Plasma keeps one from a sender that it doesn't know in no list
            const from = { "x-kde-appname": "plasma_workspace", "x-kde-eventId": "deviceAdded", "x-kde-display-appname": Plasmoid.title };
            DBus.SessionBus.asyncCall({ service: "org.freedesktop.Notifications", path: "/org/freedesktop/Notifications", iface: "org.freedesktop.Notifications", member: "Notify", signature: "(susssasa{sv}i)",
                                        arguments: [Plasmoid.title, 0, one.device.deviceIcon, one.called, i18nd("plasma_applet_org.kde.plasma.devicenotifier", "Open in File Manager"), [], from, 8000] },
                                      reply => {
                numbers = Object.assign({}, numbers, { [udi]: Number(reply.value) });
                tidy();
            }, () => {});
        }
    }
    // pulled out: its notice goes, from the list too
    function tidy(): void {
        const gone = Object.keys(numbers).filter(udi => !line(udi)), left = Object.assign({}, numbers);
        for (const udi of gone) {
            DBus.SessionBus.asyncCall({ service: "org.freedesktop.Notifications", path: "/org/freedesktop/Notifications", iface: "org.freedesktop.Notifications", member: "CloseNotification", signature: "(u)", arguments: [left[udi]] });
            delete left[udi];
        }
        if (gone.length > 0) { numbers = left }
    }

    // what the notice with this number is about
    function about(number: var): string { return Object.keys(numbers).find(udi => numbers[udi] === number) ?? "" }
    // Somebody pressed on it. False: it is gone
    function open(udi: string): bool {
        const one = line(udi);
        if (!one) {
            return false;
        }
        pressed = udi;
        if (one.damaged || one.ejects && !one.mounted) {
            owner.expanded = true;       // a repair writes on the disk: the panel offers it
        } else {
            one.open();
        }
        return true;
    }

    // Or on the system's own notice, which comes earlier: what is on that disk ("sdb") opens as soon as it is there. Without a name it is the next one that comes
    function on(disk: string, udi: string): bool { return !disk || new RegExp(`/${disk}\\d*$`).test(udi) }
    function want(disk: string): void {
        const there = disk ? here().find(l => on(disk, l.udi)) : null;
        if (there) {
            open(there.udi);
        } else {
            wish.disk = disk;
            wish.restart();
        }
    }
    readonly property Timer wish: Timer { property string disk: ""; interval: 5000; onTriggered: Ways.start("org.kde.dolphin", true) }
}
