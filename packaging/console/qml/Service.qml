// Asks tgos.console.service on the session bus, which the bus starts by itself. An answer is always an object; {error} when there is none.
import QtQuick
import org.kde.plasma.workspace.dbus as DBus

Item {
    id: service
    signal wanted()                      // console mode was started a second time: this one comes to the front
    function ask(what: string, value: var, done: var): void {
        const reply = DBus.SessionBus.asyncCall({ service: "org.tgos.ConsoleService", path: "/org/tgos/ConsoleService", iface: "org.tgos.Console1", member: "Ask",
            arguments: [new DBus.string(what), new DBus.string(JSON.stringify(value ?? {}))], signature: "(ss)" });
        const answer = () => {
            let said = null;
            if (!reply.isError) { try { said = JSON.parse(reply.value) } catch (e) { said = null } }
            done(said ?? { error: reply.isError ? reply.error.message : "no answer" });
        };
        if (reply.isFinished) { answer() } else { reply.finished.connect(answer) }
    }
    DBus.SignalWatcher {
        busType: DBus.BusType.Session
        service: "org.tgos.ConsoleService"
        path: "/org/tgos/ConsoleService"
        iface: "org.tgos.Console1"
        function dbusWanted(): void { service.wanted() }
    }
}
