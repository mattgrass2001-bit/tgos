// Adding a controller or headphones, connecting and disconnecting them. The page shows it (BluetoothPage.qml); it goes on when the page is left, because a controller that is only half added doesn't come back by itself.
import QtQuick

QtObject {
    id: pairing
    property var host
    property var busy: ({})              // the adapter and the address of each device that something is being done with: true
    signal added()

    function after(call: var, d: var, done: var): void {
        const id = d.ubi, mark = is => { const all = Object.assign({}, busy); if (is) { all[id] = true } else { delete all[id] } busy = all };
        mark(true);
        call.finished.connect(() => { mark(false); done(!call.error) });
    }
    // One that isn't trusted has to be let in each time it is turned on, in a window for a mouse
    function trust(d: var, drawing: string): void { if (drawing !== "bluetooth" && !d.trusted) { d.trusted = true } }
    function connect(d: var, name: string, drawing: string): void {
        trust(d, drawing);
        after(d.connectToDevice(), d, ok => host.say(ok ? qsTr("Connected to %1").arg(name) : qsTr("Couldn’t connect. Turn %1 on first.").arg(name), ok ? drawing : "circle-alert"));
    }
    function disconnect(d: var, drawing: string): void { trust(d, drawing); after(d.disconnectFromDevice(), d, ok => { }) }
    function add(d: var, name: string, drawing: string): void {
        after(d.pair(), d, ok => {
            if (!ok) { host.say(qsTr("Couldn’t add %1. Make its light blink again.").arg(name), "circle-alert"); return }
            added();
            connect(d, name, drawing);
        });
    }
}
