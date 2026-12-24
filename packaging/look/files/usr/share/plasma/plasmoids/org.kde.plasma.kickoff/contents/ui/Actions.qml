// What the right button offers for a program or a result: what KDE's model knows of it, and pinning.
import QtQuick
import org.kde.plasma.extras as PlasmaExtras

Item {
    id: actions

    required property var menu
    property var model: null
    property int row: -1
    property var entries: []

    function show(model: var, entry: Item, x: real, y: real): void {
        const favorites = menu.pinned, id = entry.model.favoriteId ?? "";
        const own = Array.from(entry.model.actionList ?? []);
        const pin = [];
        if (id && favorites.enabled) {
            const there = favorites.isFavorite(id);
            pin.push({ text: there ? menu.words.unpin : menu.words.pin, icon: there ? "window-unpin" : "window-pin", pin: !there, id: id });
        }
        if (own.length + pin.length === 0) {
            return;
        }
        actions.model = model;
        row = entry.index;
        popup.visualParent = entry;
        entries = own.length && pin.length ? pin.concat([{ type: "separator" }], own) : pin.concat(own);
        popup.open(x, y);
    }

    function run(action: var): void {
        if (action.pin === true) {
            menu.pinned.addFavorite(action.id);
        } else if (action.pin === false) {
            menu.pinned.removeFavorite(action.id);
        } else if (actions.model.trigger(row, action.actionId, action.actionArgument)) {
            menu.close();
        }
    }

    PlasmaExtras.Menu { id: popup; placement: PlasmaExtras.Menu.BottomPosedLeftAlignedPopup }

    Component { id: submenu; PlasmaExtras.Menu {} }

    Component {
        id: item
        PlasmaExtras.MenuItem {
            id: line
            required property var modelData
            readonly property var below: modelData.subActions ? submenu.createObject(line, { visualParent: line.action }) : null
            text: modelData.text ?? ""
            icon: modelData.icon ?? null
            separator: modelData.type === "separator"
            section: modelData.type === "title"
            enabled: modelData.type !== "title" && (modelData.enabled ?? true)
            checkable: modelData.checkable ?? false
            checked: modelData.checked ?? false
            onClicked: actions.run(modelData)
            readonly property Instantiator lines: Instantiator {
                model: line.modelData.subActions ?? []
                delegate: item
                onObjectAdded: (index, object) => line.below.addMenuItem(object)
                onObjectRemoved: (index, object) => line.below.removeMenuItem(object)
            }
        }
    }

    Instantiator {
        model: actions.entries
        delegate: item
        onObjectAdded: (index, object) => popup.addMenuItem(object)
        onObjectRemoved: (index, object) => popup.removeMenuItem(object)
    }
}
