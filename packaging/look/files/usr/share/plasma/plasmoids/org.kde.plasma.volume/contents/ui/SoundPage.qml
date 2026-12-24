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

    name: "sound"
    title: panel.words.sound
    module: "kcm_pulseaudio"

    Sound.PulseObjectFilterModel { id: outputs; filterOutInactiveDevices: true; filterVirtualDevices: true; sourceModel: Sound.SinkModel {} }
    Sound.PulseObjectFilterModel { id: inputs; filterOutInactiveDevices: true; filterVirtualDevices: true; sourceModel: Sound.SourceModel {} }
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
    component Device: Line {
        required property var model
        required property int index
        readonly property var port: model.Ports?.[model.ActivePortIndex]
        Layout.fillWidth: true
        text: model.Description || model.Name
        chooses: true
        on: model.PulseObject?.default ?? false
        onClicked: if (model.PulseObject) { model.PulseObject.default = true }
    }

    Flickable {
        id: view
        anchors.fill: parent
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        contentHeight: all.implicitHeight + 8

        ColumnLayout {
            id: all
            width: view.width - (implicitHeight + 8 > view.height ? 10 : 0)
            spacing: 2

            Head { visible: outputs.count > 0; text: i18ndc(page.domain, "@title:group listview section header", "Output Devices") }
            Repeater { model: outputs; delegate: Device { iconName: /head(set|phone)/i.test((port?.name ?? "") + model.Description + (model.FormFactor ?? "")) ? "audio-headphones" : "audio-speakers" } }

            Head { visible: inputs.count > 0; text: i18ndc(page.domain, "@title:group listview section header", "Input Devices") }
            Repeater { model: inputs; delegate: Device { iconName: "audio-input-microphone" } }
            Slide {
                readonly property var source_: Sound.PreferredDevice.source
                Layout.fillWidth: true
                Layout.rightMargin: 8
                visible: inputs.count > 0 && source_ !== null
                iconName: Sound.AudioIcon.forVolume(source, faded, "microphone-sensitivity")
                name: i18ndc(page.domain, "@title:group listview section header", "Input Devices")
                iconText: faded ? i18ndc(page.domain, "@action:button", "Unmute") : i18ndc(page.domain, "@action:button", "Mute")
                iconPressable: true
                source: source_ ? page.sound.percent(source_.volume) : 0
                faded: source_?.muted ?? false
                onMoved: value => page.sound.set(source_, value)
                onIconPressed: source_.muted = !source_.muted
            }

            Head { visible: programs.count > 0; text: i18nd(page.domain, "Applications") }
            Repeater {
                model: programs
                delegate: ColumnLayout {
                    id: program
                    required property var model
                    readonly property string name: model.Client?.name || model.Name || ""
                    Layout.fillWidth: true
                    spacing: -4
                    Text {
                        Layout.fillWidth: true
                        Layout.leftMargin: 46
                        text: program.name
                        textFormat: Text.PlainText
                        color: Kirigami.Theme.textColor
                        font: Kirigami.Theme.defaultFont
                        elide: Text.ElideRight
                        horizontalAlignment: Text.AlignLeft
                    }
                    Slide {
                        Layout.fillWidth: true
                        Layout.rightMargin: 8
                        enabled: program.model.HasVolume !== false && program.model.VolumeWritable !== false
                        iconName: program.model.Muted ? "audio-volume-muted" : program.model.IconName || "audio-volume-high"
                        name: program.name
                        iconText: program.model.Muted ? i18ndc(page.domain, "@action:button", "Unmute") : i18ndc(page.domain, "@action:button", "Mute")
                        iconPressable: true
                        source: page.sound.percent(program.model.Volume)
                        to: source > 101 ? 150 : 100
                        faded: program.model.Muted
                        onMoved: value => page.sound.set(program.model.PulseObject, value)
                        onIconPressed: program.model.PulseObject.muted = !program.model.PulseObject.muted
                    }
                }
            }
        }
    }
    Bar { view: view }
    Nothing { visible: outputs.count + inputs.count === 0; iconName: "audio-volume-muted"; text: i18nd(page.domain, "No output or input devices found") }
}
