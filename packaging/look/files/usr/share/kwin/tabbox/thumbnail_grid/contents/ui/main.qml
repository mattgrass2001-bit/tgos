// Alt+Tab: one panel with a picture of each open window. KWin holds the list and the choice; this only shows them.
// It stands in the place of KDE's grid, under the same name: that is the switcher of every account that has not chosen another one, and a version without the look
// has KDE's own again.
import QtQml
import QtQuick
import org.kde.kwin as KWin
import org.kde.plasma.core as PlasmaCore

KWin.TabBoxSwitcher {
    id: tabBox
    // Plasma always takes the glass inside KWin (blureffectwatcher.cpp of libplasma), also where nothing behind it is blurred. So this asks KWin itself.
    property bool blurs: true
    onVisibleChanged: if (visible) { asks.call(); }
    Component.onCompleted: asks.call()
    KWin.DBusCall {
        id: asks
        service: "org.kde.KWin"
        path: "/Effects"
        dbusInterface: "org.kde.kwin.Effects"
        method: "isEffectLoaded"
        arguments: ["blur"]
        onFinished: values => tabBox.blurs = values[0] === true
    }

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
