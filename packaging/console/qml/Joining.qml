// One attempt to join a network, and what has to be put away after it. The Wi-Fi and the cable have one each (Wifi.qml), because neither ends the other's.
import QtQuick

Item {
    id: joining
    property var from                    // Wifi.qml
    property string asked                // the network that was pressed last, until the PC says something about it
    property string failed
    property var fresh: null             // one that wasn't saved, or gets another password: {key, ssid, password: it has one, before: the networks that were saved already, old: the one of them with the old password}
    property var gone: null              // the same, when nobody waits for it anymore
    readonly property bool pending: asked !== "" || !!fresh || !!gone

    function start(net: var, password: string): void {
        if (asked) { drop() }
        failed = "";
        if (net.active) { tell(net); return }           // it got there by itself while the password was being typed
        if (gone?.key === net.key) { gone = null }
        asked = net.key;
        if (net.model.Uuid && !password) { from.handler.activateConnection(net.model.ConnectionPath, net.model.DevicePath, net.model.SpecificPath) }
        else {
            fresh = { key: net.key, ssid: net.model.Ssid, password: !!password, before: from.saved().map(n => n.uuid), old: net.model.ConnectionPath };
            from.handler.addAndActivateConnection(net.model.DevicePath, net.model.SpecificPath, password);
        }
        patience.restart();
    }
    // The attempt is over, without a word. After a wrong password the PC would ask for it again in a window that needs a keyboard, and would keep a network that never worked
    function drop(): void {
        asked = "";
        patience.stop();
        if (fresh) { gone = fresh; fresh = null; rest.restart() }
    }
    readonly property string unwanted: gone ? from.saved().find(n => n.ssid === gone.ssid && !n.active && !gone.before.includes(n.uuid))?.path ?? "" : ""       // among all that are saved: with the Wi-Fi off none is in reach
    onUnwantedChanged: if (unwanted) { from.handler.removeConnection(unwanted) }
    Timer { id: rest; interval: 5000; onTriggered: joining.gone = null }        // the PC may save it only now
    Timer { id: patience; interval: 25000; onTriggered: joining.gaveUp() }
    function gaveUp(): void {
        failed = asked;
        from.host.say(fresh?.password ? qsTr("Couldn’t connect. Check the password.") : qsTr("Couldn’t connect."), from.find(asked)?.cable ? "circle-alert" : "wifi-off");
        drop();
    }
    function refused(net: var): void { if (asked === net.key && net.model.ConnectionPath !== fresh?.old) { gaveUp() } }        // the PC says so itself
    // Looked for in the whole list: when KDE sorts it anew, a line that was connected becomes another network that is connected, and nothing changes in it
    function look(): void { const net = from.all.find(n => n.active && (n.key === asked || n.key === failed)); if (net) { joined(net) } }
    function joined(net: var): void {
        failed = "";
        if (asked !== net.key) { return }
        if (fresh && net.model.ConnectionPath !== fresh.old) {       // the new password works, so the network with the old one goes
            if (fresh.old) { from.handler.removeConnection(fresh.old) }
            fresh = null;
        }
        drop();
        tell(net);
    }
    function tell(net: var): void { from.host.say(net.cable ? qsTr("Connected") : qsTr("Connected to %1").arg(net.name), net.drawing) }
}
