// Alt+Tab: one panel with a picture of each open window. KWin holds the list and the choice; this only shows them.
// It stands in the place of KDE's grid, under the same name: that is the switcher of every account that has not chosen another one, and a version without the look
// has KDE's own again.
import QtQml
import QtQuick
import org.kde.kwin as KWin
import org.kde.plasma.core as PlasmaCore

KWin.TabBoxSwitcher {
    id: tabBox
    // a file of its own, because the preview in the settings has nothing to ask with: there it does not load, and the panel comes all the same
    readonly property Loader glass: Loader { source: "Glass.qml" }
    readonly property bool blurs: glass.item?.blurs ?? true
    onVisibleChanged: if (visible) { glass.item?.ask(); }

    // made for each time it opens, as KDE does it: KWin destroys the window when it closes
    Instantiator {
        active: tabBox.visible
        delegate: PlasmaCore.Dialog {
            id: dialog
            location: PlasmaCore.Types.Floating
            backgroundHints: tabBox.blurs ? PlasmaCore.Dialog.StandardBackground : PlasmaCore.Dialog.SolidBackground
            flags: Qt.ToolTip | Qt.X11BypassWindowManagerHint
            visible: true
            x: Math.round(tabBox.screenGeometry.x + (tabBox.screenGeometry.width - grid.width) / 2 - margins.left)
            y: Math.round(tabBox.screenGeometry.y + (tabBox.screenGeometry.height - grid.height) / 2 - margins.top)
            onSceneGraphError: () => {}      // without this line Qt ends KWin when the graphics card starts again

            mainItem: Pictures {
                id: grid
                switcher: tabBox
            }
        }
    }
}
