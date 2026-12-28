// What the right button offers for a program or a result: what KDE's model knows of it, and pinning.
import QtQuick
import org.kde.plasma.extras as PlasmaExtras

Item {
    id: actions

    required property var menu
    property var model: null
    property Entry entry: null
    property string id: ""
    signal pinned
    property var entries: []

    function show(model: var, entry: Item, x: real, y: real): void {
        const favorites = menu.pinned, id = entry.model.favoriteId ?? "";
        const own = Array.from(entry.model.actionList ?? []).map(x => x.actionId === "addToTaskManager" ? Object.assign({}, x, { text: menu.words.pinBar }) : x);
        const pin = [];
        if (id && favorites.enabled) {
            const there = favorites.isFavorite(id);
            if (model === favorites && entry.index > 0) {
                pin.push({ text: menu.words.moveFirst, icon: "go-first", first: true });
            }
            pin.push({ text: there ? menu.words.unpin : menu.words.pin, icon: there ? "window-unpin" : "window-pin", pin: !there });
        }
        if (own.length + pin.length === 0) {
            return;
        }
        actions.model = model;
        actions.entry = entry;
        actions.id = id;
        popup.visualParent = entry;
        entries = own.length && pin.length ? pin.concat([{ type: "separator" }], own) : pin.concat(own);
        popup.open(x, y);
    }

    function run(action: var): void {
        if (action.pin === true) {
            menu.pinned.addFavorite(id);
            pinned();
        } else if (action.pin === false) {
            menu.pinned.removeFavorite(id);
        } else if (!entry || (entry.model.favoriteId ?? "") !== id) {
            return;                      // the search went on behind this menu, and another program stands in that row now
        } else if (action.first) {
            actions.model.moveRow(entry.index, 0);
        } else if (actions.model.trigger(entry.index, action.actionId, action.actionArgument)) {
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
