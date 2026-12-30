// How far it is, and how far it still goes. A player says it only when it is asked: in between the time is counted here. What a player says is not always true, so it never
// goes past an end.
import QtQuick
import QtQuick.Layouts
import QtQuick.Templates as T
import org.kde.coreaddons as Addons
import org.kde.kirigami as Kirigami
import org.tgos.look

ColumnLayout {
    id: line
    required property var player
    property bool playing: false
    property bool open: true
    readonly property real length: Math.max(0, player?.length ?? 0)              // all in microseconds
    readonly property bool known: length > 0                                     // a station on the internet has no end: then only the time so far, and the line keeps its place
    readonly property bool movable: known && (player?.canSeek ?? false)
    property real now: 0

    spacing: 0

    readonly property real told: player?.position ?? 0
    onToldChanged: if (!knob.pressed && !sending.running) { now = held(told) }
    // An answer that is the number from before changes nothing here, as with music that is paused: so that number counts until the answer is there
    onLengthChanged: ask()
    onPlayerChanged: ask()
    function ask(): void { now = held(told); player?.updatePosition() }
    onOpenChanged: if (open) { player?.updatePosition() }

    function to(time: real): void {
        if (movable) {
            now = held(time);
            sending.restart();
        }
    }
    function by(seconds: real): void { to(held(now) + seconds * 1000000) }
    function held(time: real): real { return Math.max(0, known ? Math.min(length, time) : time) }

    Timer { id: sending; interval: 100; onTriggered: if (line.movable) { line.player.position = line.now } }
    Timer {
        interval: 1000
        repeat: true
        running: line.open && line.playing && !knob.pressed
        onTriggered: if (line.known ? line.now >= line.length : line.now === 0) { line.player.updatePosition() } else { line.now += 1000000 * (line.player?.rate || 1) }
    }

    T.Slider {
        id: knob
        Layout.fillWidth: true
        implicitHeight: 20
        from: 0
        to: Math.max(1, line.length)
        stepSize: 0
        enabled: line.movable
        focusPolicy: Qt.TabFocus
        hoverEnabled: true
        Accessible.name: so.text

        Binding on value { value: line.known ? line.held(line.now) : 0; when: !knob.pressed; restoreMode: Binding.RestoreNone }
        onMoved: line.to(value)
        Keys.onLeftPressed: line.by(mirrored ? 5 : -5)
        Keys.onRightPressed: line.by(mirrored ? -5 : 5)

        background: Item {
            Rectangle {
                anchors.verticalCenter: parent.verticalCenter
                width: parent.width
                height: 4
                radius: height / 2
                color: Qt.alpha(Kirigami.Theme.textColor, 0.2)
                Rectangle {
                    x: knob.mirrored ? parent.width - width : 0
                    width: knob.handle.visible ? knob.handle.width / 2 + knob.position * (parent.width - knob.handle.width) : knob.position * parent.width
                    height: 4
                    radius: height / 2
                    color: Kirigami.Theme.highlightColor
                }
            }
        }
        handle: Rectangle {
            visible: line.movable                // else it only shows how far it is
            x: knob.visualPosition * (knob.width - width)
            y: Math.round((knob.height - height) / 2)
            width: 16
            height: 16
            radius: 8
            color: "white"
            border { width: knob.visualFocus ? 2 : 1; color: knob.visualFocus ? Kirigami.Theme.highlightColor : Qt.rgba(0, 0, 0, 0.18) }
            scale: knob.pressed ? 1.25 : knob.hovered || knob.visualFocus ? 1.12 : 1
            Behavior on scale { NumberAnimation { duration: Kirigami.Units.shortDuration; easing.type: Easing.OutCubic } }
        }
    }

    readonly property int form: length >= 3600000000 ? 0 : Addons.FormatTypes.FoldHours       // hours only when there are some
    component Time: Text {
        textFormat: Text.PlainText
        color: Kirigami.Theme.disabledTextColor
        font.family: Fonts.small.family
        font.pointSize: Fonts.small.pointSize
        font.features: { "tnum": 1 }
        renderType: Text.NativeRendering
    }
    RowLayout {
        Time {
            id: so
            readonly property real at: knob.pressed ? knob.value : line.held(line.now)
            Layout.fillWidth: true
            text: line.known || at > 0 ? Addons.Format.formatDuration(at / 1000, line.known ? line.form : at >= 3600000000 ? 0 : Addons.FormatTypes.FoldHours) : ""
            horizontalAlignment: Text.AlignLeft
        }
        Time { visible: line.known; text: i18ndc("plasma_applet_org.kde.plasma.mediacontroller", "Remaining time for song e.g -5:42", "-%1", Addons.Format.formatDuration((line.length - knob.value) / 1000, line.form)) }
    }
}
