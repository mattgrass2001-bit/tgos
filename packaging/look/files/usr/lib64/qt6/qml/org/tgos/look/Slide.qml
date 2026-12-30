// A slider with a sign that can be pressed. It follows `source`, but never while it is being dragged, and what was asked for last counts until the PC has
// followed or half a second is over: of a held arrow key every step counts, and a slider that was let go doesn't jump back first.
import QtQuick
import QtQuick.Layouts
import QtQuick.Templates as T
import org.kde.kirigami as Kirigami

GridLayout {
    id: slide
    property string title                 // above it, when there are several
    property string iconName
    property string name
    property string iconText: name       // what a press on the sign does
    property bool iconPressable: false
    property real source: 0
    property real to: 100
    property real step: 5                // what an arrow key or a notch of the wheel moves
    property bool faded: false           // muted
    property bool turns: true            // by the wheel; not on a page that the wheel scrolls
    property real asked: NaN
    readonly property real standing: isNaN(asked) ? source : asked
    readonly property alias pressed: knob.pressed
    signal moved(real value)
    signal released
    signal iconPressed

    function ask(value: real): void {
        asked = value;
        patience.restart();
        moved(value);
    }
    onSourceChanged: if (Math.abs(source - asked) < 0.6) { asked = NaN }
    Timer { id: patience; interval: 500; onTriggered: slide.asked = NaN }

    columns: 2
    columnSpacing: 6
    rowSpacing: -4

    Text {
        Layout.columnSpan: 2
        Layout.fillWidth: true
        Layout.leftMargin: 46
        Layout.topMargin: 4
        visible: text !== ""
        text: slide.title
        textFormat: Text.PlainText
        color: Kirigami.Theme.textColor
        font: Kirigami.Theme.defaultFont
        elide: Text.ElideMiddle
        horizontalAlignment: Text.AlignLeft
        renderType: Text.NativeRendering
    }
    Push {
        visible: slide.iconPressable
        iconName: slide.iconName
        text: slide.iconText
        onClicked: slide.iconPressed()
    }
    Item {
        visible: !slide.iconPressable
        implicitWidth: 36
        implicitHeight: 36
        Kirigami.Icon { anchors.centerIn: parent; width: 22; height: 22; source: slide.iconName }
    }

    T.Slider {
        id: knob
        Layout.fillWidth: true
        Layout.rightMargin: 4
        implicitHeight: 36
        from: 0
        // Its end stays where it is while it is dragged: down from above 100 percent it would move from 150 to 100, and the sound with it from 100 to 65
        property real kept: NaN
        to: isNaN(kept) ? slide.to : kept
        stepSize: 0
        focusPolicy: Qt.TabFocus
        hoverEnabled: true
        opacity: slide.faded ? 0.45 : 1
        Accessible.name: slide.name
        Behavior on opacity { NumberAnimation { duration: Kirigami.Units.shortDuration } }

        Binding on value { value: slide.standing; when: !knob.pressed; restoreMode: Binding.RestoreNone }
        onMoved: slide.ask(value)
        onPressedChanged: { kept = pressed ? to : NaN; if (!pressed) { slide.released() } }
        // a value that is neither dragged nor the system's own came from a screen reader. Asked a moment later: when `source` and `to` change together, one of them is new first
        onValueChanged: Qt.callLater(heard)
        function heard(): void {
            if (!pressed && Math.abs(value - Math.max(from, Math.min(to, slide.standing))) > 1) { slide.ask(value); slide.released() }
        }

        function by(part: real): void {
            slide.ask(Math.max(from, Math.min(to, slide.standing + part * slide.step)));
        }
        Keys.onLeftPressed: { by(mirrored ? 1 : -1); slide.released() }
        Keys.onRightPressed: { by(mirrored ? -1 : 1); slide.released() }
        WheelHandler {
            property real turned: 0
            enabled: slide.turns
            acceptedDevices: PointerDevice.Mouse | PointerDevice.TouchPad
            onWheel: wheel => {
                turned += (wheel.angleDelta.y || -wheel.angleDelta.x) * (wheel.inverted ? -1 : 1);
                const steps = Math.trunc(turned / 120);
                turned -= steps * 120;
                if (steps !== 0) { knob.by(steps); slide.released() }
            }
        }

        background: Item {
            Rectangle {
                id: groove
                anchors.verticalCenter: parent.verticalCenter
                width: parent.width
                height: 4
                radius: height / 2
                color: Qt.alpha(Kirigami.Theme.textColor, 0.2)
                Rectangle {
                    x: knob.mirrored ? parent.width - width : 0
                    width: knob.handle.width / 2 + knob.position * (parent.width - knob.handle.width)
                    height: parent.height
                    radius: height / 2
                    color: Kirigami.Theme.highlightColor
                }
            }
        }
        handle: Rectangle {
            x: knob.visualPosition * (knob.width - width)
            y: Math.round((knob.height - height) / 2)
            width: 16
            height: 16
            radius: height / 2
            color: "white"
            border { width: knob.visualFocus ? 2 : 1; color: knob.visualFocus ? Kirigami.Theme.highlightColor : Qt.rgba(0, 0, 0, 0.18) }
            scale: knob.pressed ? 1.25 : knob.hovered || knob.visualFocus ? 1.12 : 1
            Behavior on scale { NumberAnimation { duration: Kirigami.Units.shortDuration; easing.type: Easing.OutCubic } }
        }
    }
}
