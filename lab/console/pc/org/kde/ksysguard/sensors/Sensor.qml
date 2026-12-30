import QtQuick
import tgos.pc

QtObject {
    property string sensorId
    property bool enabled: true
    readonly property var value: enabled ? Pc.sensors[sensorId] : undefined
}
