// The volume and the place the sound goes to, from KDE's own part for it. Without that part, or without any output, the menu leaves both out.
import QtQuick
import org.kde.plasma.private.volume

Item {
    id: sound
    readonly property var sink: PreferredDevice.sink
    readonly property bool there: !!sink && sink.name !== "auto_null"
    readonly property real level: there ? sink.volume / PulseAudio.NormalVolume : 0
    readonly property bool muted: there && sink.muted
    readonly property string output: there ? sink.description : ""
    readonly property int outputs: list.count

    function louder(by: real): bool {
        const next = Math.max(0, Math.min(1, Math.round((level + by) * 20) / 20));
        if (!there || Math.abs(next - level) < 0.001) { return false }
        sink.volume = Math.round(next * PulseAudio.NormalVolume);
        if (sink.muted && by > 0) { sink.muted = false }
        return true;
    }
    function next(): bool {
        for (let i = 0; i < list.count; i++) {
            if (list.itemAt(i).device === sink) { list.itemAt((i + 1) % list.count).device.default = true; return list.count > 1 }
        }
        return false;
    }
    Repeater {
        id: list
        model: PulseObjectFilterModel { sourceModel: SinkModel {} filterOutInactiveDevices: true }
        Item { required property var model; readonly property var device: model.PulseObject }
    }
}
