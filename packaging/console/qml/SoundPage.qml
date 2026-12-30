import QtQuick
import org.kde.plasma.private.volume

Page {
    id: page
    note: rows.length ? "" : qsTr("No sound device found.")
    rows: block(outputs, PreferredDevice.sink, "out", qsTr("Play sound on"), "volume-2", "volume-x").concat(block(inputs, PreferredDevice.source, "in", qsTr("Microphone"), "mic", "mic-off"))

    function louder(device: var, by: real): bool {
        const now = device.volume / PulseAudio.NormalVolume, next = Math.max(0, Math.min(Math.max(1, now), Math.round((now + by) * 20) / 20)), heard = device.muted && by > 0;       // KDE can go above 100, and nothing louder comes from here
        if (!heard && Math.abs(next - now) < 0.001) { return false }
        device.volume = Math.round(next * PulseAudio.NormalVolume);
        if (heard) { device.muted = false }
        return true;
    }
    function block(list: var, chosen: var, key: string, title: string, drawing: string, quiet: string): var {
        const all = [];
        for (let i = 0; i < list.count; i++) { const d = list.itemAt(i)?.device; if (d && d.name !== "auto_null") { all.push(d) } }
        if (!all.length) { return [] }
        const top = [{ key: key + "-title", head: title }], out = key === "out";
        if (chosen) { top.splice(out ? 0 : 1, 0, { key: key + "-level", first: out, text: out ? qsTr("Volume") : title, icon: chosen.muted ? quiet : drawing, level: chosen.volume / PulseAudio.NormalVolume, turn: x => louder(chosen, 0.05 * x), slide: to => louder(chosen, to - chosen.volume / PulseAudio.NormalVolume), act: () => { chosen.muted = !chosen.muted } }) }
        return top.concat(all.map(d => ({ key: key + d.name, text: plain(OutputNames.of(d, all, out)), marked: d === chosen, act: () => d.default = true })));
    }
    Repeater { id: outputs; model: PulseObjectFilterModel { sourceModel: SinkModel {} filterOutInactiveDevices: true } Item { required property var model; readonly property var device: model.PulseObject } }
    Repeater { id: inputs; model: PulseObjectFilterModel { sourceModel: SourceModel {} filterOutInactiveDevices: true; filterVirtualDevices: true } Item { required property var model; readonly property var device: model.PulseObject } }
}
