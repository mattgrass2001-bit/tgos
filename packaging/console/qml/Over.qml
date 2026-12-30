// The window for what lies over a game: the menu, what is open, the settings and every question (`cover` in Main.qml moves into it and back). KWin has it on its layer over all others, and it takes no key,
// so the game stays the window in use. Many a game leaves the full screen when it isn't anymore. The mouse works in it. The buttons of the controller come from the service, which holds the controller meanwhile.
import QtQuick
import org.kde.layershell as LayerShell

Item {
    id: over
    property bool open: false
    readonly property alias place: sheet.contentItem
    readonly property bool there: sheet.drawn
    signal taken()                       // KWin has closed it, which it does when the screen goes: a TV that is turned off or switched to something else
    signal back()                        // the mouse (Pointer.qml)
    signal rolled(int by)
    function hide(): void { pointer.hide() }

    Window {
        id: sheet
        property bool drawn: false       // its first picture is on the screen
        transientParent: null
        screen: over.Window.window?.screen ?? null
        visible: over.open
        onVisibleChanged: if (!visible) { drawn = false; if (over.open) { over.taken() } }
        onFrameSwapped: drawn = visible
        color: "transparent"
        title: "TGOS"
        flags: Qt.FramelessWindowHint | Qt.WindowDoesNotAcceptFocus
        LayerShell.Window.layer: LayerShell.Window.LayerOverlay
        LayerShell.Window.anchors: LayerShell.Window.AnchorTop | LayerShell.Window.AnchorBottom | LayerShell.Window.AnchorLeft | LayerShell.Window.AnchorRight
        LayerShell.Window.keyboardInteractivity: LayerShell.Window.KeyboardInteractivityNone
        LayerShell.Window.activateOnShow: false
        LayerShell.Window.exclusionZone: -1
        LayerShell.Window.scope: "on-screen-display"
        Pointer { id: pointer; anchors.fill: parent; z: 2; onBack: over.back(); onRolled: by => over.rolled(by) }          // above `cover`, which has the z of 1: each MouseArea there has the shape of an arrow of its own
    }
}
