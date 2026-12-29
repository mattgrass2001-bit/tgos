// The pictures in rows. All sizes are known before the panel shows, so nothing moves when the pictures arrive.
import QtQuick
import org.kde.kirigami as Kirigami
import org.kde.kwin as KWin

FocusScope {
    id: grid
    required property KWin.TabBoxSwitcher switcher

    readonly property int count: windows.count
    readonly property int current: switcher.currentIndex
    readonly property rect screen: switcher.screenGeometry
    readonly property int roomWide: screen.width * 0.9 - 16
    readonly property int roomHigh: screen.height * 0.8 - 16
    // a picture has the shape of the screen, but is never a strip on a very wide or an upright one
    readonly property real shape: Math.max(1.25, Math.min(1.9, screen.width / Math.max(1, screen.height)))
    readonly property int nameHeight: Math.max(22, Math.ceil(letters.height))
    readonly property var plan: arrange(count)
    readonly property int cardWide: plan.picture + 16
    readonly property int cardHigh: Math.round(plan.picture / shape) + nameHeight + 24
    readonly property int contentHigh: plan.rows * (cardHigh + 8) - 8
    readonly property bool turned: Application.layoutDirection === Qt.RightToLeft

    focus: true
    width: count > 0 ? plan.columns * (cardWide + 8) - 8 : nothing.implicitWidth + 48
    height: count > 0 ? Math.min(contentHigh, roomHigh) : nothing.implicitHeight + 48
    Accessible.role: Accessible.List

    FontMetrics { id: letters; font: Kirigami.Theme.defaultFont }

    // As few rows as possible while the pictures are large enough to know a window by, else the largest pictures that fit. Very many windows get small ones, and the
    // rows that do not fit are scrolled to.
    function arrange(windows) {
        let best = { rows: 1, columns: 1, picture: 0 };
        for (let rows = 1; rows <= Math.max(1, windows); ++rows) {
            const columns = Math.max(1, Math.ceil(windows / rows));
            const wide = Math.floor((roomWide + 8) / columns) - 8 - 16;
            const high = (Math.floor((roomHigh + 8) / rows) - 8 - 24 - nameHeight) * shape;
            const picture = Math.floor(Math.min(320, wide, high));
            if (picture > best.picture) {
                best = { rows: rows, columns: columns, picture: picture };
            }
            if (picture >= 200) {
                break;
            }
        }
        if (best.picture < 144) {
            const columns = Math.max(1, Math.min(windows, Math.floor((roomWide + 8) / (144 + 16 + 8))));
            best = { rows: Math.ceil(windows / columns), columns: columns, picture: 144 };
        }
        return best;
    }

    // the last row stands in the middle
    function columnsIn(row) {
        return row < plan.rows - 1 ? plan.columns : count - row * plan.columns;
    }
    function placeOf(index) {
        const row = Math.floor(index / plan.columns), columns = columnsIn(row);
        const column = turned ? columns - 1 - index % plan.columns : index % plan.columns;
        return Qt.point(Math.round((plan.columns - columns) * (cardWide + 8) / 2) + column * (cardWide + 8), row * (cardHigh + 8));
    }

    function choose(index) {
        if (index >= 0 && index < count) {
            switcher.currentIndex = index;
        }
    }
    // to the window above or below, whichever stands nearest
    function chooseRow(step) {
        const row = Math.floor(current / plan.columns) + step;
        if (row < 0 || row >= plan.rows) {
            return;
        }
        const x = placeOf(current).x;
        let nearest = -1;
        for (let i = row * plan.columns; i < row * plan.columns + columnsIn(row); ++i) {
            if (nearest < 0 || Math.abs(placeOf(i).x - x) < Math.abs(placeOf(nearest).x - x)) {
                nearest = i;
            }
        }
        choose(nearest);
    }
    // KWin remembers only the number of the chosen window, and when a window goes, the same number is another one, or none, and then KWin takes the first. Here the choice
    // stays with its window. When that one closes too, it goes on to the next that is still there, from where it stood when it was chosen.
    property var listed: []
    property int chosen: 0
    onCurrentChanged: if (count === listed.length) { remember(); }
    Component.onCompleted: remember()
    function remember() {
        listed = Array.from({ length: count }, (_, i) => String(windows.itemAt(i)?.windowId));
        chosen = current;
    }
    function keepChoice() {
        const before = listed.slice(chosen).concat(listed.slice(0, chosen));
        remember();
        const next = before.find(id => listed.includes(id));
        if (next !== undefined) {
            choose(listed.indexOf(next));
        }
    }
    function step(by) {
        choose((current + by + count) % Math.max(1, count));
    }

    Keys.onLeftPressed: step(turned ? 1 : -1)
    Keys.onRightPressed: step(turned ? -1 : 1)
    Keys.onUpPressed: chooseRow(-1)
    Keys.onDownPressed: chooseRow(1)

    HoverHandler {
        id: pointer
        property var first: null
        property bool moved: false
        onPointChanged: {
            const at = point.scenePosition;
            if (!first) {
                first = Qt.point(at.x, at.y);
            } else if (Math.abs(at.x - first.x) + Math.abs(at.y - first.y) > 4) {
                moved = true;
            }
        }
    }

    Flickable {
        id: view
        anchors.fill: parent
        contentWidth: width
        contentHeight: grid.contentHigh
        clip: contentHeight > height
        interactive: contentHeight > height
        boundsBehavior: Flickable.StopAtBounds
        // the chosen window is always in sight, with a piece of its neighbors
        contentY: {
            const row = grid.count > 0 ? Math.floor(grid.current / grid.plan.columns) : 0, high = grid.cardHigh + 8;
            return Math.max(0, Math.min(Math.max(0, grid.contentHigh - height), row * high - (height - grid.cardHigh) / 2));
        }
        Behavior on contentY {
            enabled: view.settled
            NumberAnimation { duration: Kirigami.Units.shortDuration; easing.type: Easing.OutCubic }
        }
        property bool settled: false
        Component.onCompleted: settled = true

        Repeater {
            id: windows
            model: grid.switcher.model
            onCountChanged: Qt.callLater(grid.keepChoice)
            delegate: Card {
                required property int index
                readonly property point place: grid.placeOf(index)
                x: place.x
                y: place.y
                width: grid.cardWide
                height: grid.cardHigh
                nameHeight: grid.nameHeight
                chosen: index === grid.current
                pointed: pointer.moved
                // a picture that is far out of sight is not drawn
                seen: y + height > view.contentY - height && y < view.contentY + view.height + height
                onClicked: grid.switcher.model.activate(index)
                onCloses: grid.switcher.model.close(index)
            }
        }
    }

    Text {
        id: nothing
        anchors.centerIn: parent
        visible: grid.count === 0
        text: i18ndc("kwin", "@info:placeholder no entries in the task switcher", "No open windows")
        textFormat: Text.PlainText
        color: Kirigami.Theme.disabledTextColor
        font: Kirigami.Theme.defaultFont
        renderType: Text.NativeRendering
    }
}
