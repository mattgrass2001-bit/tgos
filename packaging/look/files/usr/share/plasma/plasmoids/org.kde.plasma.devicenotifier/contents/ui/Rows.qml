// The lines of what is plugged in, for the panel and for the card. KDE takes a stick out of its list as soon as it has no power any more, which is the very moment to say
// that it can be unplugged: its line stays here for a few seconds more, at the same place, and then closes.
import QtQuick
import org.kde.kirigami as Kirigami

Column {
    id: rows
    required property var devices
    property var only: null              // the ones to show, else all of them
    property bool shown: true
    readonly property bool empty: parting.length === 0 && (only ? !slots.some(s => s?.wanted) : all.count === 0)
    readonly property bool busy: slots.some(s => s?.wanted && s.busy)
    signal opened
    signal ended(bool well)

    spacing: 2

    property var slots: []
    function count(): void { slots = [...Array(all.count).keys()].map(i => all.itemAt(i)) }

    // "can be removed" is true until something on the same stick is in use again, and KDE says that only of the part that is used
    function used(which: Item): void { for (const s of slots) { if (s && s.drive !== which && s.drive.safe) { s.drive.heard = true } } }

    // {at: the row that it stands before, device: what was known of it}
    property var parting: []
    property real folded: 0
    onShownChanged: if (!shown) { staying.stop(); closing.stop(); parting = [] }
    // not while the pointer is here: another one's button would come to stand under it
    HoverHandler { id: over; onHoveredChanged: if (!hovered && rows.parting.length > 0 && !staying.running) { closing.start() } }
    Timer { id: staying; interval: 5000; onTriggered: if (!over.hovered) { closing.start() } }
    NumberAnimation { id: closing; target: rows; property: "folded"; to: 1; duration: Kirigami.Units.longDuration; easing.type: Easing.OutCubic; onFinished: rows.parting = [] }

    // the others make room, but only when one comes or goes: when a line opens, they go along with it
    Timer { id: moving; interval: Kirigami.Units.longDuration }
    move: Transition { enabled: moving.running; NumberAnimation { property: "y"; duration: Kirigami.Units.longDuration; easing.type: Easing.OutCubic } }

    component Goodbye: Column {
        id: goodbye
        required property int at
        width: rows.width
        height: visible ? implicitHeight * (1 - rows.folded) : 0
        visible: here.count > 0
        opacity: 1 - rows.folded
        clip: rows.folded > 0
        spacing: 2
        bottomPadding: 2
        Repeater {
            id: here
            model: rows.parting.filter(p => goodbye.at < 0 ? p.at >= all.count : p.at === goodbye.at)
            Drive {
                required property var modelData
                width: goodbye.width
                device: modelData.device
            }
        }
    }

    Repeater {
        id: all
        model: rows.devices
        onItemAdded: index => {
            if (rows.parting.length > 0) { rows.parting = rows.parting.map(p => ({ at: p.at + (p.at >= index), device: p.device })) }
            moving.restart();
            Qt.callLater(rows.count);
        }
        onItemRemoved: (index, item) => {
            const said = item.wanted && item.drive.safe && Date.now() - item.drive.since < 4000;       // KDE keeps some lines by itself: those were read already
            if (said || rows.parting.length > 0) {
                rows.parting = [...rows.parting.filter(p => p.at <= index), ...(said ? [{ at: index, device: item.last }] : []), ...rows.parting.filter(p => p.at > index).map(p => ({ at: p.at - 1, device: p.device }))];
            }
            if (said) {
                closing.stop();
                rows.folded = 0;
                staying.restart();
            } else {
                moving.restart();
            }
            Qt.callLater(rows.count);
        }
        Column {
            id: slot
            required property int index
            required property var model
            readonly property alias drive: drive
            readonly property bool busy: drive.busy
            readonly property bool wanted: !rows.only || rows.only.includes(model.deviceUdi)
            // read before the row is gone
            readonly property var last: ({ deviceDescription: model.deviceDescription, deviceIcon: model.deviceIcon, deviceMessage: model.deviceMessage, deviceState: model.deviceState,
                                           deviceIsBusy: false, deviceMounted: false, deviceOperationResult: 0, deviceSize: 0, deviceFreeSpace: 0 })
            width: rows.width
            visible: wanted || before.visible
            Goodbye { id: before; at: slot.index }
            Drive {
                id: drive
                width: slot.width
                visible: slot.wanted
                device: slot.model
                shown: rows.shown
                onOpened: rows.opened()
                onMountedChanged: if (mounted) { rows.used(drive) }
                onEnded: well => { if (slot.wanted) { rows.ended(well) } }
            }
            NumberAnimation on opacity { from: 0; to: 1; duration: Kirigami.Units.longDuration; easing.type: Easing.OutCubic }
        }
    }
    Goodbye { at: -1 }
}
