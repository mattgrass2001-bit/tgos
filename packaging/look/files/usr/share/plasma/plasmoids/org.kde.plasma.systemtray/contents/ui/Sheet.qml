// The place for what one part of Plasma has to show. It comes and goes as `Page` does, but it is there at once when the pop-up itself has just come.
import QtQuick
import QtQuick.Layouts
import org.kde.kirigami as Kirigami
import org.kde.plasma.extras as Extras

FocusScope {
    id: sheet
    required property var board
    property Item applet
    readonly property Item full: applet?.fullRepresentationItem ?? null
    readonly property bool here: board.sheet === sheet

    // Ours say how high they are. One of another maker often says only how small it may be, and got a large square from KDE: it gets a fair part of it
    readonly property real least: full ? Math.max(0, full.Layout.minimumHeight) : 0
    readonly property real most: full && full.Layout.maximumHeight > 0 ? full.Layout.maximumHeight : Infinity
    readonly property real wants: !full ? 0 : full.Layout.preferredHeight > 0 ? full.Layout.preferredHeight : Math.max(full.implicitHeight, Math.round(320 * board.home.letters))
    readonly property real tall: Math.max(least, Math.min(wants, most))
    readonly property real wide: full ? Math.max(0, full.Layout.minimumWidth) : 0

    width: board.wide
    height: Math.min(tall, board.room)
    visible: opacity > 0
    enabled: here
    opacity: here ? 1 : 0
    transform: Translate {
        y: sheet.here ? 0 : 10
        Behavior on y { enabled: sheet.board.moving; NumberAnimation { duration: Kirigami.Units.longDuration; easing.type: Easing.OutCubic } }
    }
    Behavior on opacity { enabled: sheet.board.moving; NumberAnimation { duration: sheet.here ? Kirigami.Units.longDuration : Kirigami.Units.shortDuration / 2; easing.type: Easing.OutCubic } }

    onFullChanged: take()
    function take(): void {
        for (const old of [...whole.contentItem.children]) { if (old !== full) { board.store(old) } }
        if (!full) {
            return;
        }
        for (const side of ["fill", "centerIn", "left", "right", "top", "bottom", "horizontalCenter", "verticalCenter"]) { full.anchors[side] = undefined }
        full.parent = whole.contentItem;
        full.x = 0;
        full.y = 0;
        full.width = Qt.binding(() => sheet.width);
        full.height = Qt.binding(() => whole.contentHeight);
        full.visible = true;
        // the title line is ours; a second ground behind the buttons of the item would look like a second title
        for (const part of [full.header, full.footer]) { if (part instanceof Extras.PlasmoidHeading && part.background) { part.background.visible = false } }
    }

    // on a low screen, or one with a large scale, not all of it may fit
    Flickable {
        id: whole
        anchors.fill: parent
        contentHeight: Math.max(height, sheet.least)
        interactive: contentHeight > height + 1
        clip: interactive
        boundsBehavior: Flickable.StopAtBounds
    }
}
