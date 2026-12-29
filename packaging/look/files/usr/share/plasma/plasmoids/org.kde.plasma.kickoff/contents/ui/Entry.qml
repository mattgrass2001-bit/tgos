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
    // a page of Settings, or a part of the desktop: its sign is a line drawing, and stands on a tile here, between programs that all have one
    readonly property bool line: typeof model.decoration === "string" && /^(preferences-(?!system$|desktop-emoticons$)|network-(?!workgroup$)|input-(keyboard|touch|mouse|tablet)|system-(log-out|lock|run|users|shutdown|reboot|suspend)|media-optical|emblem-|redshift|plasma-search|document-|clock|tools-|user-trash|smartphone|camera-|ktip|krunner|xorg|lighttable|view-|edit-|window-)/.test(model.decoration)
    signal activated
    signal menuWanted(real x, real y)
    // a pinned tile can be dragged to another place
    property bool movable: false
    readonly property bool moving: movable && area.dragging
    signal dragged(real x, real y)
    signal dropped

    Accessible.role: Accessible.Button
    Accessible.name: name
    Accessible.description: about
    Accessible.onPressAction: activated()

    opacity: moving ? 0.3 : 1
    Behavior on opacity { NumberAnimation { duration: Kirigami.Units.shortDuration } }

    Press {
        anchors { fill: parent; margins: entry.tile ? 2 : 0 }
        hovered: area.containsMouse
        pressed: area.pressed
        chosen: entry.chosen
    }

    Loader {
        active: entry.line
        anchors.fill: icon
        scale: icon.scale
        sourceComponent: Tile { source: entry.model.decoration }
    }

    Kirigami.Icon {
        id: icon
        source: entry.model.decoration ?? "application-x-executable"
        opacity: entry.line ? 0 : 1
        width: entry.tile ? 48 : 32
        roundToIconSize: false
        height: width
        x: entry.tile ? Math.round((entry.width - width) / 2) : LayoutMirroring.enabled ? entry.width - width - 10 : 10
        y: entry.tile ? 10 : Math.round((entry.height - height) / 2)
        scale: area.pressed ? 0.92 : 1
        Behavior on scale { NumberAnimation { duration: area.pressed ? Kirigami.Units.shortDuration / 2 : Kirigami.Units.longDuration; easing.type: Easing.OutCubic } }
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
        font: entry.tile ? Fonts.small : Kirigami.Theme.defaultFont
        horizontalAlignment: entry.tile ? Text.AlignHCenter : Text.AlignLeft
        // a word that is too long for its line ends in dots, not in the middle of the next line; when it is the first one, there is no second line
        readonly property bool wide: letters.advanceWidth(text.split(" ")[0]) > width
        wrapMode: entry.tile && !wide ? Text.WordWrap : Text.NoWrap
        maximumLineCount: entry.tile && !wide ? 2 : 1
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
        font: Fonts.small
        horizontalAlignment: Text.AlignLeft
        elide: Text.ElideRight
        renderType: Text.NativeRendering
    }

    MouseArea {
        id: area
        anchors.fill: parent
        hoverEnabled: true
        acceptedButtons: Qt.LeftButton | Qt.RightButton
        property bool dragging: false
        property bool finger: false            // onPressAndHold says of every press that Qt made it
        property point from
        preventStealing: dragging
        onPositionChanged: mouse => {
            if (entry.movable && pressedButtons === Qt.LeftButton && (dragging || Math.abs(mouse.x - from.x) + Math.abs(mouse.y - from.y) > Application.styleHints.startDragDistance)) {
                dragging = true;
                entry.dragged(mouse.x, mouse.y);
            }
        }
        onPressed: mouse => { from = Qt.point(mouse.x, mouse.y); finger = mouse.source !== Qt.MouseEventNotSynthesized }
        // "clicked" comes right after "released", and not at all after a long press
        function settle(): void { dragging = false }
        onReleased: if (dragging) { entry.dropped(); Qt.callLater(settle) }
        onCanceled: { dragging = false; entry.dropped() }
        // the menu comes with the release: one that opens during the press keeps the release, and this place then takes no second press
        onClicked: mouse => { if (mouse.button === Qt.RightButton) { entry.menuWanted(mouse.x, mouse.y) } else if (!dragging) { entry.activated() } }
        onPressAndHold: mouse => { if (finger && !dragging) { entry.menuWanted(mouse.x, mouse.y) } else { mouse.accepted = false } }
    }
}
