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
        const more = menu.start.more, own = [], places = [];
        const onBar = Boolean(more) && menu.start.buttons(id).length > 0;     // KDE doesn't find a pinned file there, and would go on offering to pin it
        for (const x of Array.from(entry.model.actionList ?? [])) {
            if (x.actionId === "addToTaskManager") {
                if (!onBar) {
                    places.unshift(Object.assign({}, x, { text: menu.words.pinBar }));
                }
            } else if (x.actionId === "addToDesktop") {
                places.push(Object.assign({}, x, { text: more?.word("DesktopShortcut") ?? x.text, icon: "user-desktop" }));
            } else if (x.actionId !== "manageApplication" || !more) {
                own.push(Object.assign({}, x, { text: x.text?.replace("Edit Application", "Edit App") }));
            } else if (more.removable(id)) {
                own.push(Object.assign({}, x, { text: more.word("Uninstall"), icon: "edit-delete" }));
            }
        }
        if (onBar) {
            places.unshift({ text: menu.words.unpinBar, icon: "window-unpin", unpinBar: true });
        }
        const pin = [];
        if (id && favorites.enabled) {
            const there = favorites.isFavorite(id);
            if (model === favorites && entry.index > 0) {
                pin.push({ text: menu.words.moveFirst, icon: "go-first", first: true });
            }
            pin.push({ text: there ? menu.words.unpin : menu.words.pin, icon: there ? "window-unpin" : "window-pin", pin: !there });
        }
        // no line at an end, and no two in a row
        const all = [...pin, ...places, { type: "separator" }, ...own].filter((x, i, list) => x.type !== "separator" || (i > 0 && list[i - 1].type !== "separator"));
        while (all.length && all[all.length - 1].type === "separator") {
            all.pop();
        }
        if (all.length === 0) {
            return;
        }
        actions.model = model;
        actions.entry = entry;
        actions.id = id;
        popup.visualParent = entry;
        entries = all;
        popup.open(x, y);
    }

    function run(action: var): void {
        if (action.pin === true) {
            menu.pinned.addFavorite(id);
            pinned();
        } else if (action.pin === false) {
            menu.pinned.removeFavorite(id);
        } else if (action.unpinBar) {
            menu.start.buttons(id).forEach(x => x.remove());
        } else if (!entry || (entry.model.favoriteId ?? "") !== id) {
            return;                      // the search went on behind this menu, and another program stands in that row now
        } else if (action.actionId === "addToDesktop" && menu.start.more?.programShortcut(id)) {
            return;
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
