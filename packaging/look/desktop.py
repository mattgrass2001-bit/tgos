"""Puts what Windows 10 has into the menu of the desktop's empty space: three files of KDE's desktop with the few changes below, by their exact text, as taskbar.py does it for the bar.
When KDE has changed one of the places, the build stops here and says which.
Usage: python3 -I -B desktop.py ROOT"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from resources import replaced                               # noqa: E402  beside this file

PACKAGE = "usr/share/plasma/plasmoids/org.kde.desktopcontainment/contents"
CHANGES = {
    "ui/FolderViewLayer.qml": [
        ("""        focus: true
        isRootView: Plasmoid.isContainment
""", """        focus: true
        visible: !Plasmoid.isContainment || !folderViewLayerComponent.more || Plasmoid.configuration.showIcons
        isRootView: Plasmoid.isContainment
"""),
        ("""                appletAction.visible = modelAction.visible;
            }
        }
    }
""", """                appletAction.visible = modelAction.visible;
            }
        }
        pasteShortcutAction.enabled = more?.canPaste(folderView.model.resolvedUrl) ?? false;
    }

    // What the menu of Windows 10 has here and KDE's does not. The desktop comes up without this module too: its menu is KDE's then
    readonly property QtObject more: {
        try {
            return Qt.createQmlObject("import org.tgos.menus\\nMenus {}", folderViewLayerComponent);
        } catch (error) {
            console.warn("tgos: the desktop's menu is KDE's own:", error);
            return null;
        }
    }

    function asInWindows(): list<QtObject> {
        const kdes = name => folderView.model.action(name);
        const line = () => separator.createObject(folderViewLayerComponent);
        const sortBy = more.takeSortBy(viewPropertiesMenu.menu);
        if (Plasmoid.isContainment) {
            more.add(viewPropertiesMenu.menu, showIconsAction);
        }
        return [viewPropertiesAction, sortBy, refreshAction, line(), kdes("paste"), pasteShortcutAction, kdes("undo"), kdes("emptyTrash"), line(), kdes("newMenu")].filter(action => action);
    }

    Component { id: separator; PlasmaCore.Action { isSeparator: true } }

    PlasmaCore.Action {
        id: refreshAction
        text: folderViewLayerComponent.more?.word("Refresh") ?? ""
        icon.name: "view-refresh"
        shortcut: "F5"
        onTriggered: {
            folderView.model.refresh();
            blink.restart();
        }
    }
    // the icons go and come back, so that a press shows although nothing was new
    SequentialAnimation {
        id: blink
        PropertyAction { target: folderView; property: "opacity"; value: 0 }
        PauseAnimation { duration: 60 }
        NumberAnimation { target: folderView; property: "opacity"; to: 1; duration: Kirigami.Units.shortDuration }
        onStopped: folderView.opacity = 1
    }

    PlasmaCore.Action {
        id: pasteShortcutAction
        text: folderViewLayerComponent.more?.word("PasteShortcut") ?? ""
        icon.name: "insert-link"
        onTriggered: folderViewLayerComponent.more.pasteShortcut(folderView.model.resolvedUrl)
    }

    PlasmaCore.Action {
        id: showIconsAction
        text: folderViewLayerComponent.more?.word("ShowIcons") ?? ""
        checkable: true
        checked: Plasmoid.configuration.showIcons
        onTriggered: Plasmoid.configuration.showIcons = !Plasmoid.configuration.showIcons
    }
"""),
        ("""        text: i18nc("@item:inmenu opens submenu with view options like sorting", "Icons")
""", """        text: folderViewLayerComponent.more?.word("View") ?? i18nc("@item:inmenu opens submenu with view options like sorting", "Icons")
"""),
        ("""        for (let i = 0, len = sharedActions.length; i < len; i++) {
            const actionName = sharedActions[i];
            const modelAction = folderView.model.action(actionName);
            Plasmoid.contextualActions.push(modelAction)
""", """        if (more) {
            for (const action of asInWindows()) {
                Plasmoid.contextualActions.push(action);
            }
        }
        for (let i = 0, len = more ? 0 : sharedActions.length; i < len; i++) {
            const actionName = sharedActions[i];
            const modelAction = folderView.model.action(actionName);
            Plasmoid.contextualActions.push(modelAction)
"""),
    ],
    "ui/FolderView.qml": [                                   # what is dropped must not land in a folder that nobody sees
        ("let item = itemAt(x, y)\n", "let item = main.visible ? itemAt(x, y) : null\n"),
    ],
    "config/main.xml": [
        ("""    <entry name="showHiddenFiles" type="Bool">
""", """    <entry name="showIcons" type="Bool">
      <label>Show the icons of the desktop.</label>
      <default>true</default>
    </entry>
    <entry name="showHiddenFiles" type="Bool">
"""),
    ],
}


def change(root: Path) -> None:
    for name, changes in CHANGES.items():
        file = root / PACKAGE / name
        text = file.read_text()
        if "for TGOS on " in text[:600]:
            continue                                         # install.sh ran before
        now = replaced("desktop.py", name, text, changes)
        # KDE's licenses ask that a changed file says so, with the date. A comment may not stand before the first line of XML
        note = "Changed for TGOS on 2026-12-29 while its image was built, by packaging/look/desktop.py of https://github.com/mattgrass2001-bit/tgos"
        first, rest = now.split("\n", 1)
        file.write_text(f"{first}\n<!-- {note} -->\n{rest}" if name.endswith(".xml") else f"// {note}\n{now}")


if __name__ == "__main__":
    change(Path(sys.argv[1]))
