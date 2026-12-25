// One key: a calm ground that answers the finger at once. What stands on it goes inside.
import QtQuick
import QtQuick.VirtualKeyboard
import QtQuick.VirtualKeyboard.Styles
import org.kde.kirigami as Kirigami
import org.kde.plasma.keyboard
import org.tgos.look

KeyPanel {
    id: key
    default property alias content: face.data
    property bool filled: false          // the one key that matters
    readonly property bool down: control?.pressed ?? false
    readonly property color ink: filled ? BreezeConstants.onAccent : BreezeConstants.ink

    soundEffect: PlasmaKeyboardSettings.soundEnabled ? "qrc:///sounds/keyboard_tick2_quiet.wav" : ""

    Item {
        anchors { fill: parent; margins: 3 }        // so there are 6 between two keys
        opacity: key.control?.enabled ?? true ? 1 : 0.45
        Rectangle { anchors.fill: parent; radius: 8; color: key.filled ? BreezeConstants.accent : Qt.alpha(BreezeConstants.ink, 0.09) }
        Press { anchors.fill: parent; pressed: key.down }
        Item {
            id: face
            anchors.fill: parent
            scale: key.down ? 0.92 : 1
            Behavior on scale { NumberAnimation { duration: key.down ? Kirigami.Units.shortDuration / 2 : Kirigami.Units.longDuration; easing.type: Easing.OutCubic } }
        }
    }
    Connections {
        target: key.control
        function onPressedChanged(): void { if (key.control.pressed && PlasmaKeyboardSettings.vibrationEnabled) { Vibration.vibrate(PlasmaKeyboardSettings.vibrationMs) } }
    }
}
