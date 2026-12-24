// A slider with a sign that can be pressed. It follows `source`, but never while it is being dragged.
import QtQuick
import QtQuick.Layouts
import QtQuick.Templates as T
import org.kde.kirigami as Kirigami

RowLayout {
    id: slide
    property string iconName
    property string name
    property string iconText: name       // what a press on the sign does
    property bool iconPressable: false
    property real source: 0
    property real to: 100
    property real step: 5                // what an arrow key or a notch of the wheel moves
    property bool faded: false           // muted
    readonly property alias pressed: knob.pressed
    signal moved(real value)
    signal released
    signal iconPressed

    spacing: 6
    implicitHeight: 36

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
        to: slide.to
        stepSize: 0
        focusPolicy: Qt.TabFocus
        hoverEnabled: true
        opacity: slide.faded ? 0.5 : 1
        Accessible.name: slide.name
        Behavior on opacity { NumberAnimation { duration: Kirigami.Units.shortDuration } }

        Binding on value { value: slide.source; when: !knob.pressed; restoreMode: Binding.RestoreNone }
        onMoved: slide.moved(value)
        onPressedChanged: if (!pressed) { slide.released() }
        // a value that is neither dragged nor the system's own came from a screen reader. Asked a moment later: when `source` and `to` change together, one of them is new first
        onValueChanged: Qt.callLater(heard)
        function heard(): void {
            if (!pressed && Math.abs(value - Math.max(from, Math.min(to, slide.source))) > 1) { slide.moved(value); slide.released() }
        }

        function by(part: real): void {
            const next = Math.max(from, Math.min(to, value + part * slide.step));
            slide.moved(next);
        }
        Keys.onLeftPressed: { by(mirrored ? 1 : -1); slide.released() }
        Keys.onRightPressed: { by(mirrored ? -1 : 1); slide.released() }
        WheelHandler {
            property real turned: 0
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
                radius: 2
                color: Qt.alpha(Kirigami.Theme.textColor, 0.2)
                Rectangle {
                    x: knob.mirrored ? parent.width - width : 0
                    width: knob.handle.width / 2 + knob.position * (parent.width - knob.handle.width)
                    height: parent.height
                    radius: 2
                    color: Kirigami.Theme.highlightColor
                }
            }
        }
        handle: Rectangle {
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
}
