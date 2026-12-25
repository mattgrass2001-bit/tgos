// The sign in the bar: a press opens the panel, the middle button stops and goes on, the wheel makes it louder. Outside the tray there is room for the cover and the title too.
import QtQuick
import QtQuick.Layouts
import org.kde.kirigami as Kirigami
import org.kde.plasma.core as PlasmaCore
import org.kde.plasma.plasmoid
import org.tgos.look

MouseArea {
    id: sign
    required property var owner
    readonly property bool upright: Plasmoid.formFactor === PlasmaCore.Types.Vertical
    readonly property bool wide: !owner.inTray && Plasmoid.formFactor === PlasmaCore.Types.Horizontal && owner.track !== ""
    readonly property int thick: upright ? width : height
    readonly property int length: wide ? Math.min(parts.implicitWidth, 200 * owner.letters) + 20 : thick - 8

    Layout.minimumWidth: owner.inTray || upright ? 0 : length
    Layout.preferredWidth: owner.inTray || upright ? -1 : length
    Layout.maximumWidth: owner.inTray || upright ? Infinity : length
    Layout.minimumHeight: !owner.inTray && upright ? length : 0
    Layout.maximumHeight: !owner.inTray && upright ? length : Infinity

    property bool wasExpanded: false
    property int turned: 0
    hoverEnabled: true
    activeFocusOnTab: !owner.inTray
    acceptedButtons: Qt.LeftButton | Qt.MiddleButton | Qt.BackButton | Qt.ForwardButton
    Accessible.role: Accessible.Button
    Accessible.name: owner.toolTipMainText
    Accessible.description: owner.artist
    Accessible.onPressAction: owner.expanded = !owner.expanded
    Keys.onReturnPressed: owner.expanded = !owner.expanded
    Keys.onEnterPressed: owner.expanded = !owner.expanded
    Keys.onSpacePressed: owner.expanded = !owner.expanded

    onPressed: wasExpanded = owner.expanded
    onClicked: mouse => {
        switch (mouse.button) {
        case Qt.MiddleButton: owner.toggle(); break;
        case Qt.BackButton: owner.previous(); break;
        case Qt.ForwardButton: owner.next(); break;
        default: owner.expanded = !wasExpanded;
        }
    }
    onWheel: wheel => {
        turned += (wheel.inverted ? -1 : 1) * (wheel.angleDelta.y || -wheel.angleDelta.x);
        const steps = Math.trunc(turned / 120);
        if (steps !== 0) {
            turned -= steps * 120;
            owner.louder(steps);
        }
    }

    Press {
        anchors.centerIn: parent
        width: sign.upright ? sign.thick - 8 : parent.width - 2
        height: sign.upright ? parent.height - 2 : sign.thick - 8
        radius: 12
        hovered: sign.containsMouse
        pressed: sign.pressed
        chosen: sign.activeFocus
        visible: !sign.owner.inTray              // the tray has its own
    }

    Kirigami.Icon {
        readonly property int size: sign.owner.inTray ? Math.min(parent.width, parent.height) : 22
        anchors.centerIn: parent
        width: size
        height: size
        visible: !sign.wide
        source: Plasmoid.icon
        active: sign.owner.inTray && sign.containsMouse
    }

    RowLayout {
        id: parts
        anchors { fill: parent; leftMargin: 10; rightMargin: 10 }
        visible: sign.wide
        spacing: 8
        Cover { implicitWidth: 32; implicitHeight: 32; source: sign.owner.player?.artUrl ?? ""; program: sign.owner.player?.iconName ?? "" }
        ColumnLayout {
            spacing: 0
            Text {
                Layout.fillWidth: true
                text: sign.owner.track
                textFormat: Text.PlainText
                color: sign.owner.playing ? Kirigami.Theme.textColor : Kirigami.Theme.disabledTextColor
                font: Kirigami.Theme.defaultFont
                elide: Text.ElideRight
                maximumLineCount: 1
                horizontalAlignment: Text.AlignLeft
                renderType: Text.NativeRendering
            }
            Text {
                Layout.fillWidth: true
                visible: text !== "" && sign.height >= 40 * sign.owner.letters
                text: sign.owner.artist
                textFormat: Text.PlainText
                color: Kirigami.Theme.disabledTextColor
                font: Fonts.small
                elide: Text.ElideRight
                maximumLineCount: 1
                horizontalAlignment: Text.AlignLeft
                renderType: Text.NativeRendering
            }
        }
    }
}
