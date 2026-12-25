// Something was just plugged in, and its line shows itself above the sign for a moment. It is a message and not the panel: the window manager gives a panel the keyboard as
// soon as it opens, and somebody who plays or writes keeps it.
import QtQuick
import org.kde.kirigami as Kirigami
import org.kde.plasma.core as PlasmaCore
import org.kde.plasma.plasmoid

QtObject {
    id: came
    required property var owner
    property var list: []
    readonly property bool visible: window?.visible ?? false
    property var window: null

    function add(udi: string): void {
        list = [udi, ...list.filter(u => u !== udi)];
        soon.restart();
        going.restart();
    }
    function leave(): void { soon.stop(); if (window) { window.visible = false } list = [] }

    // the sign itself comes into the bar at the same moment, and a stick with several parts reports one after the other
    readonly property Timer soon: Timer { interval: 250; onTriggered: if (came.list.length > 0) { came.show() } }
    // it goes by itself, but not while the pointer is on it or something is being done
    property bool held: false
    onHeldChanged: if (!held) { going.restart() }
    readonly property Timer going: Timer { interval: 8000; onTriggered: if (!came.held) { came.leave() } }
    function show(): void {
        if (!window) { window = sheet.createObject(came.owner) }
        const around = came.owner.Window.window;
        const sign = !around ? null : around.visible ? came.owner : around.visualParent ?? null;       // behind the arrow of the tray nobody sees the sign: then the tray
        const bar = sign?.Window.window, upright = Plasmoid.formFactor === PlasmaCore.Types.Vertical;
        if (bar) {
            const at = sign.mapToItem(null, 0, 0);
            place.parent = sign;
            place.x = upright ? -at.x : 0;
            place.y = upright ? 0 : -at.y;
            place.width = upright ? bar.width : sign.width;
            place.height = upright ? sign.height : bar.height;
            window.visualParent = place;
        } else {                         // Plasma makes the hidden part of the tray only when somebody opens it: until then the end of the bar
            const screen = Plasmoid.containment.screenGeometry, free = Plasmoid.containment.availableScreenRect, edge = Plasmoid.location;
            const start = edge === PlasmaCore.Types.LeftEdge || edge !== PlasmaCore.Types.RightEdge && Application.layoutDirection === Qt.RightToLeft;
            window.visualParent = null;
            window.x = screen.x + (start ? free.x + 8 : free.x + free.width - window.mainItem.width - 24);
            window.y = screen.y + (edge === PlasmaCore.Types.TopEdge ? free.y : free.y + free.height - window.mainItem.height - 16);
        }
        window.visible = true;
    }

    // The card stands right on the item that it belongs to. This one is as thick as the bar's window, and that has the space around a bar that floats in it
    readonly property Item place: Item {}

    readonly property Component sheet: Component {
        PlasmaCore.Dialog {
            id: window
            type: PlasmaCore.Dialog.Notification
            flags: Qt.WindowDoesNotAcceptFocus
            location: Plasmoid.location
            // Above 0 it has all of its edges. The bar tells what stands in it whether it floats: in the tray that is the tray
            floating: ((Plasmoid.containmentDisplayHints | Plasmoid.containment.containmentDisplayHints) & PlasmaCore.Types.ContainmentPrefersFloatingApplets) ? 8 : 0
            hideOnWindowDeactivate: false
            onVisibleChanged: if (visible) { came.going.restart() }

            mainItem: Item {
                width: Math.round(340 * came.owner.letters)
                height: Math.max(52, Math.min(lines.implicitHeight, came.owner.room))
                LayoutMirroring.enabled: Application.layoutDirection === Qt.RightToLeft
                LayoutMirroring.childrenInherit: true
                HoverHandler { id: hover }
                Binding { target: came; property: "held"; value: hover.hovered || lines.busy }
                Rows {
                    id: lines
                    width: parent.width
                    devices: came.owner.devices
                    only: came.list
                    shown: window.visible
                    onOpened: came.leave()
                    onEnded: well => { came.owner.tell(well); came.going.restart() }
                    onEmptyChanged: if (empty && window.visible) { Qt.callLater(came.leave) }        // pulled out again
                }
            }
        }
    }
}
