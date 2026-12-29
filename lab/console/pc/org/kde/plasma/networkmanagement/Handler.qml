import QtQuick
import tgos.pc

QtObject {
    id: handler
    signal connectionActivationFailed(string connectionPath, string message)
    function enableWireless(on: bool): void { Pc.note("wireless", on) }
    function activateConnection(connection: string, device: string, access: string): void { Pc.note("join saved", connection) }
    function addAndActivateConnection(device: string, access: string, password: string): void { Pc.note("join", access, password ?? "") }
    function deactivateConnection(connection: string, device: string): void { Pc.note("leave", connection) }
    function removeConnection(connection: string): void { Pc.note("forget", connection) }
    function requestScan(): void { Pc.note("scan") }
    Component.onCompleted: Pc.radio = handler
}
