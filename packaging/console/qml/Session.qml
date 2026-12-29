// Sleep, restart and off, from KDE's own part for it.
import org.kde.plasma.private.sessions
import org.kde.plasma.workspace.dbus as DBus

SessionManagement {
    function ends(done: var): void {      // whether the session is on its way out, whoever asked for it
        const reply = DBus.SessionBus.asyncCall({ service: "org.kde.ksmserver", path: "/KSMServer", iface: "org.kde.KSMServerInterface", member: "isShuttingDown", arguments: [], signature: "" });
        reply.finished.connect(() => done(!reply.isError && !!reply.value));
    }
    readonly property int skip: SessionManagement.Skip       // for restart and off: we have asked already, and KDE's own question needs a mouse
}
