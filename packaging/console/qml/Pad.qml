// The buttons of the controller, from tgos.console.pad on the session bus. It hears all of them only while one of our windows is in front, or the menu lies over a game.
import QtQuick
import org.kde.plasma.workspace.dbus as DBus

Item {
    id: pad
    property string how: "center"        // how much of them we want: center, all, or hold: all of them, and nobody else hears any
    property bool alone: false           // whether they can be held like that
    readonly property bool there: there_.registered
    property int charge: -1
    property bool center: true           // whether it has a center button that we know
    property string kind                 // xbox, playstation, nintendo, steam or steam-2015: whose signs the buttons have
    property bool here: false            // a controller is there
    property bool lost: false            // the last one has gone, and none has come back
    signal came(bool is)                 // one is back, or the last one has gone
    signal go(int x, int y)
    signal press(bool down)
    signal key(string what)

    function listen(): void {
        DBus.SessionBus.asyncCall({ service: "org.tgos.ConsoleService", path: "/org/tgos/Pad", iface: "org.tgos.Pad1", member: "Listen", arguments: [new DBus.string(how)], signature: "(s)" });
    }
    onHowChanged: listen()
    onThereChanged: { charge = -1; kind = ""; center = true; here = alone = false; if (there) { listen() } }
    Timer { interval: 2000; repeat: true; running: !pad.there; triggeredOnStart: true; onTriggered: pad.listen() }       // asking starts it, also after it has ended

    DBus.DBusServiceWatcher { id: there_; busType: DBus.BusType.Session; watchedService: "org.tgos.ConsoleService" }
    DBus.SignalWatcher {
        busType: DBus.BusType.Session
        service: "org.tgos.ConsoleService"
        path: "/org/tgos/Pad"
        iface: "org.tgos.Pad1"
        function dbusGo(x, y): void { pad.go(x, y) }
        function dbusPress(down): void { pad.press(down) }
        function dbusKey(what): void { pad.key(what) }
        function dbusBattery(percent): void { pad.charge = percent }
        function dbusKind(kind): void { pad.kind = kind }
        function dbusAlone(can): void { pad.alone = can }
        function dbusCenter(there): void { pad.center = there }
        function dbusHere(is): void { const news = is ? pad.lost : pad.here; pad.here = is; if (news) { pad.lost = !is; pad.came(is) } }
    }
}
