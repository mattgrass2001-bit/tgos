// One program, game page or search result: a tile (icon above its name) or a row (icon beside it).
import QtQuick
import QtQuick.Layouts
import org.kde.kirigami as Kirigami
import org.kde.plasma.components as PlasmaComponents
import org.tgos.look

Item {
    id: entry

    required property var model
    required property int index
    property bool tile: false
    property bool chosen: false
    readonly property string name: model.display ?? ""
    readonly property string about: model.description ?? ""
    readonly property alias icon: icon
    signal activated
    signal menuWanted(real x, real y)
    signal pointed

    Accessible.role: Accessible.Button
    Accessible.name: name
    Accessible.description: about
    Accessible.onPressAction: activated()

    Press {
        anchors { fill: parent; margins: entry.tile ? 2 : 0 }
        radius: entry.tile ? 12 : 8
        hovered: area.containsMouse
        pressed: area.pressed
        chosen: entry.chosen
    }

    Kirigami.Icon {
        id: icon
        source: entry.model.decoration ?? "application-x-executable"
        width: entry.tile ? 48 : 32
        roundToIconSize: false
        height: width
        x: entry.tile ? Math.round((entry.width - width) / 2) : LayoutMirroring.enabled ? entry.width - width - 10 : 10
        y: entry.tile ? 10 : Math.round((entry.height - height) / 2)
        scale: area.pressed ? 0.9 : 1
        Behavior on scale { NumberAnimation { duration: area.pressed ? Kirigami.Units.shortDuration / 2 : Kirigami.Units.longDuration; easing.type: area.pressed ? Easing.OutQuad : Easing.OutBack } }
    }

    // a result of the search can come without a sign of its own
    Kirigami.Icon { anchors.fill: icon; visible: !icon.valid; roundToIconSize: false; source: "application-x-executable" }

    Text {
        id: label
        anchors {
            left: entry.tile ? parent.left : icon.right; right: parent.right
            leftMargin: entry.tile ? 6 : 12; rightMargin: entry.tile ? 6 : 12
            top: entry.tile ? icon.bottom : undefined; topMargin: 7
            verticalCenter: entry.tile ? undefined : parent.verticalCenter
            verticalCenterOffset: !entry.tile && second.visible ? -Math.round(second.height / 2) : 0
        }
        text: entry.name.replace(/\n/g, " ")
        textFormat: Text.PlainText
        color: Kirigami.Theme.textColor
        font { family: Kirigami.Theme.defaultFont.family; pointSize: Kirigami.Theme.defaultFont.pointSize - (entry.tile ? 1 : 0) }
        horizontalAlignment: entry.tile ? Text.AlignHCenter : Text.AlignLeft
        wrapMode: entry.tile ? Text.WordWrap : Text.NoWrap              // a word that is too long for its line ends in dots, not in the middle of the next line
        maximumLineCount: entry.tile ? 2 : 1
        elide: Text.ElideRight
        renderType: Text.NativeRendering
        // letters of another script are higher than these, and would push the second line out of the tile
        lineHeightMode: entry.tile ? Text.FixedHeight : Text.ProportionalHeight
        lineHeight: entry.tile ? Math.ceil(letters.height) : 1
        FontMetrics { id: letters; font: label.font }
    }

    PlasmaComponents.ToolTip.text: name
    PlasmaComponents.ToolTip.visible: area.containsMouse && label.truncated
    PlasmaComponents.ToolTip.delay: Kirigami.Units.toolTipDelay

    Text {
        id: second
        visible: !entry.tile && text.length > 0 && entry.height > 46
        anchors { left: label.left; right: label.right; top: label.bottom }
        text: entry.about.replace(/\n/g, " ")
        textFormat: Text.PlainText
        color: Kirigami.Theme.disabledTextColor
        font: Kirigami.Theme.smallFont
        horizontalAlignment: Text.AlignLeft
        elide: Text.ElideRight
        renderType: Text.NativeRendering
    }

    MouseArea {
        id: area
        anchors.fill: parent
        hoverEnabled: true
        acceptedButtons: Qt.LeftButton | Qt.RightButton
        onPositionChanged: entry.pointed()
        onPressed: mouse => { if (mouse.button === Qt.RightButton) entry.menuWanted(mouse.x, mouse.y) }
        onClicked: mouse => { if (mouse.button === Qt.LeftButton) entry.activated() }
        onPressAndHold: mouse => { if (mouse.source !== Qt.MouseEventNotSynthesized) entry.menuWanted(mouse.x, mouse.y) }
    }
}
