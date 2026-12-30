// The graphics card, the processor and the memory for the performance overlay, as KDE's System Monitor reads them. What this PC doesn't say has no line.
import QtQuick
import org.kde.ksysguard.sensors as Sensors

Item {
    id: sensors
    // The card with the most memory of its own: beside it there is often a small one in the processor, which no game runs on
    readonly property int card: {
        let best = -1, most = 0;
        for (let i = 0; i < cards.count; i++) { const size = cards.itemAt(i)?.size.value ?? 0; if (size > most) { best = i; most = size } }
        return best;
    }
    function read(): var {
        const percent = s => s.value === undefined ? "" : Math.round(s.value) + "%", heat = s => s.value > 0 ? Math.round(s.value) + "°" : "";
        const gigabytes = (used, all) => used.value > 0 && all > 0 ? qsTr("%1 of %2 GB").arg((used.value / 2 ** 30).toFixed(1)).arg((all / 2 ** 30).toFixed(all < 2 ** 32 ? 1 : 0)) : "";
        const line = (text, ...values) => ({ text: text, value: values.filter(v => v).join("  ") });
        return [line(qsTr("Graphics card"), percent(load), heat(warmth)), line(qsTr("Video memory"), gigabytes(used, most.value ?? 0)), line(qsTr("Processor"), percent(busy), heat(hot)), line(qsTr("Memory"), gigabytes(taken, whole.value ?? 0))].filter(l => l.value);
    }
    Repeater {
        id: cards
        model: 8
        Item { required property int index; readonly property Sensors.Sensor size: Sensors.Sensor { sensorId: "gpu/gpu" + index + "/totalVram" } }
    }
    readonly property string its: card < 0 ? "" : "gpu/gpu" + card
    Sensors.Sensor { id: load; enabled: sensors.its !== ""; sensorId: sensors.its && sensors.its + "/usage" }
    Sensors.Sensor { id: warmth; enabled: sensors.its !== ""; sensorId: sensors.its && sensors.its + "/temperature" }
    Sensors.Sensor { id: used; enabled: sensors.its !== ""; sensorId: sensors.its && sensors.its + "/usedVram" }
    Sensors.Sensor { id: most; enabled: sensors.its !== ""; sensorId: sensors.its && sensors.its + "/totalVram" }
    Sensors.Sensor { id: busy; sensorId: "cpu/all/usage" }
    Sensors.Sensor { id: hot; sensorId: "cpu/all/averageTemperature" }
    Sensors.Sensor { id: taken; sensorId: "memory/physical/used" }
    Sensors.Sensor { id: whole; sensorId: "memory/physical/total" }
}
