// The place where a window will land while it is dragged to an edge or into a tile. KWin makes this once and tells through `outline` when it shows and where.
// It lies in the place of KDE's file: KWin has no second choice when the file it is told to use is missing, and a version without the look has KDE's own again.
import QtQuick
import org.kde.kirigami as Kirigami
import org.kde.kwin as KWin     // with a name of its own: it has a "Window" too

Window {
    id: window
    readonly property rect place: outline.geometry
    // the window is the whole screen: so the shape can go from one place to the next without a jump
    readonly property var output: KWin.Workspace.screenAt(Qt.point(place.x + place.width / 2, place.y + place.height / 2))
    readonly property rect screen: KWin.Workspace.clientArea(KWin.Workspace.ScreenArea, output, KWin.Workspace.currentDesktop)
    readonly property rect usable: KWin.Workspace.clientArea(KWin.Workspace.MaximizeArea, output, KWin.Workspace.currentDesktop)
    // a window that touches the edge of the screen has square corners there, any other one round ones
    readonly property bool touches: Math.abs(place.x - usable.x) < 1 || Math.abs(place.y - usable.y) < 1
        || Math.abs(place.x + place.width - usable.x - usable.width) < 1 || Math.abs(place.y + place.height - usable.y - usable.height) < 1
    property bool moves: false

    flags: Qt.BypassWindowManagerHint | Qt.FramelessWindowHint | Qt.WindowTransparentForInput
    color: "transparent"
    x: screen.x
    y: screen.y
    width: screen.width
    height: screen.height
    visible: outline.active

    onSceneGraphError: (error, message) => console.warn("outline: scene graph error:", message)      // without this line Qt ends KWin when the graphics card starts again
    onVisibleChanged: if (visible) { begin(); }
    onOutputChanged: if (visible) { begin(); }
    onPlaceChanged: if (visible) { go(place, touches ? 0 : 12); }

    function go(to, corner) {
        shape.x = to.x - screen.x;
        shape.y = to.y - screen.y;
        shape.width = to.width;
        shape.height = to.height;
        shape.radius = corner;
    }
    // out of the window that is dragged
    function begin() {
        const from = outline.visualParentGeometry;
        moves = false;
        shape.opacity = 0;
        if (from.width > 0 && from.height > 0) {
            go(from, 12);
        } else {
            go(place, touches ? 0 : 12);
        }
        moves = true;
        shape.opacity = 1;
        go(place, touches ? 0 : 12);
    }

    component Motion: NumberAnimation { duration: Kirigami.Units.longDuration; easing.type: Easing.OutCubic }

    Rectangle {
        id: shape
        color: Qt.alpha(Kirigami.Theme.highlightColor, 0.22)
        border { width: 2; color: Kirigami.Theme.highlightColor }

        Behavior on x { enabled: window.moves; Motion {} }
        Behavior on y { enabled: window.moves; Motion {} }
        Behavior on width { enabled: window.moves; Motion {} }
        Behavior on height { enabled: window.moves; Motion {} }
        Behavior on radius { enabled: window.moves; Motion {} }
        Behavior on opacity { enabled: window.moves; Motion {} }
    }
}
