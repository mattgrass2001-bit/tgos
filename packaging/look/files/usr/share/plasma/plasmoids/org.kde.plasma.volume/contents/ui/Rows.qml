// The lines of a page that lists what is in reach. They stand in a Repeater and not in a ListView, which takes the arrow keys for itself, throws a line away as soon
// as it is out of sight, also one that somebody is typing into, and gives the keyboard's mark from line to line in the order in which they were made.
import QtQuick
import org.kde.kirigami as Kirigami

Flickable {
    id: rows
    property alias model: lines.model
    property alias delegate: lines.delegate
    readonly property alias count: lines.count
    readonly property real across: width - (contentHeight > height ? 10 : 0)

    // the keyboard's mark belongs to a name and not to a place: what has just been connected moves up, and Enter must not reach what stands there now
    property string held: ""
    function hold(row: Item): void { held = row.key }
    function moved(row: Item): void { if (row.marked && row.key !== held) { Qt.callLater(follow) } }
    function follow(): void {
        for (let i = 0; i < count; ++i) {
            const row = lines.itemAt(i);
            if (row?.key === held) {
                row.take();
                return;
            }
        }
    }

    // a line that opens moves the ones below it by itself
    function calm(): void { opening.restart() }
    function straighten(): void { column.forceLayout() }

    anchors.fill: parent
    clip: true
    boundsBehavior: Flickable.StopAtBounds
    contentHeight: column.height
    interactive: contentHeight > height

    Timer { id: opening; interval: Kirigami.Units.longDuration + 50 }
    Column {
        id: column
        move: Transition {
            enabled: !opening.running
            NumberAnimation { properties: "y"; duration: Kirigami.Units.longDuration; easing.type: Easing.OutCubic }
        }
        Repeater { id: lines }
    }
}
