// The volume and the place the sound goes to, from KDE's own part for it. Without that part, or without any output, the menu leaves both out.
import QtQuick
import org.kde.plasma.private.volume

Item {
    id: sound
    readonly property var sink: PreferredDevice.sink
    readonly property bool there: !!sink && sink.name !== "auto_null"
    readonly property real level: there ? sink.volume / PulseAudio.NormalVolume : 0
    readonly property bool muted: there && sink.muted
    readonly property var all: { const found = []; for (let i = 0; i < list.count; i++) { const d = list.itemAt(i)?.device; if (d) { found.push(d) } } return found }
    readonly property string output: there ? OutputNames.of(sink, all, true) : ""

    // Somebody turned it with the keyboard or on the TV's remote: Plasma's bar for it is not there
    signal turned()
    property bool ours: false
    readonly property string now: there ? sink.name + (muted ? " off" : " " + Math.round(level * 100)) : ""
    property string was: ""
    onNowChanged: { if (!ours && was && now && now.split(" ")[0] === was.split(" ")[0]) { turned() } was = now; ours = false }
    function louder(by: real): bool {
        const next = Math.max(0, Math.min(Math.max(1, level), Math.round((level + by) * 20) / 20)), heard = muted && by > 0;       // KDE can go above 100, and nothing louder comes from here
        if (!there || !heard && Math.abs(next - level) < 0.001) { return false }
        ours = true;
        sink.volume = Math.round(next * PulseAudio.NormalVolume);
        if (heard) { sink.muted = false }
        return true;
    }
    function next(): bool {
        const at = all.indexOf(sink);
        if (at < 0 || all.length < 2) { return false }
        all[(at + 1) % all.length].default = true;
        return true;
    }
    Repeater {
        id: list
        model: PulseObjectFilterModel { sourceModel: SinkModel {} filterOutInactiveDevices: true }
        Item { required property var model; readonly property var device: model.PulseObject }
    }
}
