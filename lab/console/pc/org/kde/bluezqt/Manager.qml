pragma Singleton
import QtQuick
import tgos.pc

QtObject {
    readonly property bool operational: true
    property bool bluetoothBlocked: false
    readonly property bool bluetoothOperational: !bluetoothBlocked
    property var adapters: [adapter]
    property var devices: Pc.devices
    property QtObject adapter: QtObject {
        property bool powered: true
        property bool discovering: false
        function startDiscovery(): void { discovering = true; Pc.note("search") }
        function stopDiscovery(): void { discovering = false; Pc.note("search ends") }
        function removeDevice(device: var): void { Pc.note("unpair", device.address); Pc.devices = Pc.devices.filter(d => d !== device) }
    }
}
