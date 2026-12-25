// What the page for signing in asks of the system. It comes by a Loader: without this part everybody can still sign in
import QtQuick
import org.kde.plasma.workspace.dbus as DBus

QtObject {
    property int others: 0               // people whose desktop is still open on this PC. A new one would end this screen
    property var open: []                // accounts without a password. The accounts service tells that to every program on this PC

    // the daemon behind this screen waits forever for a password check that does not come back, and takes no other name until then
    function again(): void {
        DBus.SessionBus.asyncCall({ service: "org.freedesktop.systemd1", path: "/org/freedesktop/systemd1", iface: "org.freedesktop.systemd1.Manager", member: "StartUnit",
            arguments: [new DBus.string("tgos-sign-in-again.service"), new DBus.string("replace")], signature: "(ss)" });
    }
    Component.onCompleted: {
        DBus.SystemBus.asyncCall({ service: "org.freedesktop.login1", path: "/org/freedesktop/login1", iface: "org.freedesktop.login1.Manager", member: "ListSessions" },
            reply => others = new Set([...reply.value].filter(one => Number(one[1]) >= 1000 && String(one[3]) !== "").map(one => String(one[2]))).size,
            error => console.warn("tgos-sign-in: logind says nothing about others:", error.error.message));
        const accounts = "org.freedesktop.Accounts", silent = error => console.warn("tgos-sign-in: the accounts service says nothing about the people here:", error.error.message);
        DBus.SystemBus.asyncCall({ service: accounts, path: "/org/freedesktop/Accounts", iface: accounts, member: "ListCachedUsers" }, reply => [...reply.value].forEach(one =>
            DBus.SystemBus.asyncCall({ service: accounts, path: String(one), iface: "org.freedesktop.DBus.Properties", member: "GetAll", arguments: [new DBus.string(accounts + ".User")], signature: "(s)" },
                reply => { if (Number(reply.value.PasswordMode) === 2) { open = [...open, String(reply.value.UserName)] } }, silent)), silent);          // 2: "none"
    }
}
