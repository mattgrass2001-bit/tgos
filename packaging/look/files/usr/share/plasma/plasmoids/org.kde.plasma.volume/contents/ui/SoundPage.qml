// Where the sound goes, which microphone is used, and how loud each program is.
import QtQuick
import QtQuick.Layouts
import org.kde.kirigami as Kirigami
import org.kde.plasma.private.volume as Sound
import org.tgos.look

Subpage {
    id: page
    readonly property string domain: "plasma_applet_org.kde.plasma.volume"
    readonly property var sound: panel.status.sound
    readonly property bool there: Sound.Context.state === Sound.Context.State.Ready

    name: "sound"
    title: panel.words.sound
    module: "kcm_pulseaudio"
    scrolls: view

    // Virtual outputs are mixers and loopbacks that nobody wants to see, except one that is in use, such as a surround effect for headphones. It then stays in the
    // list, or the way back to it would be gone with the first press on another line
    property var used: []
    function inUse(device: var): void {
        if (device?.virtualDevice && !used.includes(device.name)) {
            used = used.concat(device.name);
        }
    }
    readonly property var sink_: Sound.PreferredDevice.sink
    readonly property var source_: Sound.PreferredDevice.source
    onSink_Changed: inUse(sink_)
    onSource_Changed: inUse(source_)
    Component.onCompleted: { inUse(sink_); inUse(source_) }

    component Devices: Sound.PulseObjectFilterModel {
        filterOutInactiveDevices: true
        filters: { const used = page.used; return [{ role: "PulseObject", value: device => !device?.virtualDevice || used.includes(device.name) }] }
    }
    Devices { id: outputs; sourceModel: Sound.SinkModel {} }
    Devices { id: inputs; sourceModel: Sound.SourceModel {} }
    Sound.PulseObjectFilterModel {
        id: programs
        filters: [ { role: "VirtualStream", value: false }, { role: "Client", value: client => client?.name !== "libcanberra" } ]
        sourceModel: Sound.SinkInputModel {}
    }

    component Head: Text {
        Layout.fillWidth: true
        Layout.topMargin: 8
        Layout.leftMargin: 10
        textFormat: Text.PlainText
        color: Kirigami.Theme.disabledTextColor
        font: Kirigami.Theme.smallFont
        horizontalAlignment: Text.AlignLeft
    }
    // One line for a device, or one for each of its sockets when something is plugged into more than one: headphones in front and speakers at the back
    component Device: ColumnLayout {
        id: device
        required property var model
        property bool speaks: true
        readonly property var object: model.PulseObject
        readonly property string label: model.Description || model.Name
        readonly property var sockets: {
            const open = Array.from(model.Ports ?? []).map((port, at) => ({ at: at, name: port.name, label: port.description, there: port.availability !== Sound.Port.Unavailable })).filter(port => port.there);
            return open.length > 1 ? open : [{ at: -1, name: model.Ports?.[model.ActivePortIndex]?.name ?? "", label: "" }];
        }
        Layout.fillWidth: true
        spacing: 2
        Repeater {
            model: device.sockets
            delegate: Line {
                required property var modelData
                Layout.fillWidth: true
                iconName: !device.speaks ? "audio-input-microphone" : /head(set|phone)/i.test(modelData.name + modelData.label + (modelData.at < 0 ? device.label + (device.model.FormFactor ?? "") : "")) ? "audio-headphones" : "audio-speakers"
                text: modelData.label || device.label
                about: modelData.label ? device.label : ""
                ends: true
                chooses: true
                on: (device.object?.default ?? false) && (modelData.at < 0 || device.model.ActivePortIndex === modelData.at)
                onClicked: {
                    if (modelData.at >= 0) {
                        device.object.activePortIndex = modelData.at;
                    }
                    device.object.default = true;
                }
            }
        }
    }

    Flickable {
        id: view
        anchors.fill: parent
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        contentHeight: all.implicitHeight + 8
        interactive: contentHeight > height

        ColumnLayout {
            id: all
            width: view.width - (view.interactive ? 10 : 0)
            spacing: 2

            Head { visible: outputs.count > 0; text: Say.it(i18ndc(page.domain, "@title:group listview section header", "Output Devices")) }
            Repeater { model: outputs; delegate: Device {} }

            Head { visible: inputs.count > 0; text: Say.it(i18ndc(page.domain, "@title:group listview section header", "Input Devices")) }
            Repeater { model: inputs; delegate: Device { speaks: false } }
            Slide {
                Layout.fillWidth: true
                Layout.rightMargin: 8
                visible: inputs.count > 0 && page.source_ !== null
                iconName: Sound.AudioIcon.forVolume(source, faded, "microphone-sensitivity")
                name: Say.it(i18ndc(page.domain, "@title:group listview section header", "Input Devices"))
                iconText: faded ? i18ndc(page.domain, "@action:button", "Unmute") : i18ndc(page.domain, "@action:button", "Mute")
                iconPressable: true
                turns: false
                source: page.source_ ? page.sound.percent(page.source_.volume) : 0
                faded: page.source_?.muted ?? false
                onMoved: value => page.sound.set(page.source_, value)
                onIconPressed: page.source_.muted = !page.source_.muted
            }

            Head { visible: programs.count > 0; text: i18nd(page.domain, "Applications") }
            Repeater {
                model: programs
                delegate: Slide {
                    id: program
                    required property var model
                    // two tabs of a browser are two sounds of one program; a name that every program gives its sound says nothing
                    readonly property string piece: model.Properties?.["media.name"] ?? ""
                    title: [model.Client?.name || model.Name, /playback|audio|stream|alsa|pulse|pipewire/i.test(piece) ? "" : piece].filter(t => t).join(" · ")
                    Layout.fillWidth: true
                    Layout.rightMargin: 8
                    enabled: model.HasVolume !== false && model.VolumeWritable !== false
                    iconName: model.Muted ? "audio-volume-muted" : model.IconName || "audio-volume-high"
                    name: title
                    iconText: model.Muted ? i18ndc(page.domain, "@action:button", "Unmute") : i18ndc(page.domain, "@action:button", "Mute")
                    iconPressable: true
                    turns: false
                    source: page.sound.percent(model.Volume)
                    to: source > 101 ? 150 : 100
                    faded: model.Muted
                    onMoved: value => page.sound.set(model.PulseObject, value)
                    onIconPressed: model.PulseObject.muted = !model.PulseObject.muted
                }
            }
        }
    }
    Bar { view: view }
    Nothing {
        visible: outputs.count + inputs.count === 0
        iconName: "audio-volume-muted"
        text: page.there ? i18nd(page.domain, "No output or input devices found") : i18ndc(page.domain, "@label", "Connection to the Sound Service Lost")
        more: page.there ? "" : i18ndc(page.domain, "@info reconnecting to pulseaudio", "Trying to reconnect…")
    }
}
