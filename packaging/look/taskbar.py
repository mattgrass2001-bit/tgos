"""Puts our buttons of the bar in the place of KDE's: KDE's own files, taken out of its program, with the few changes below.
A copy of the five thousand lines in the repository would miss KDE's repairs. When KDE has changed one of the places, the build stops here and says which.
Usage: python3 -I -B taskbar.py ROOT"""
import json
import re
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from resources import replaced, resources                    # noqa: E402  beside this file

PROGRAM = "usr/lib64/qt6/plugins/plasma/applets/org.kde.plasma.taskmanager.so"
PACKAGE = "usr/share/plasma/plasmoids/org.kde.plasma.icontasks"
NAME = "org.tgos.taskbar"                                   # the second name of KDE's program, which makes Plasma take our files and its types
DOMAIN = "plasma_applet_org.kde.plasma.taskmanager"

CHANGES = {
    "Task.qml": [
        # see `misses` in main.qml
        ("    Keys.onReturnPressed: event => TaskManagerApplet", "    Keys.onReturnPressed: event => tasksRoot.misses(model) || TaskManagerApplet"),
        ("            TaskManagerApplet.TaskTools.activateTask(modelIndex(), model, point.modifiers,", "            tasksRoot.misses(model) || TaskManagerApplet.TaskTools.activateTask(modelIndex(), model, point.modifiers,"),
        # The menu opens when the button is let go, as on Windows, and the picture answers to the press. KDE opens it with the press: the menu then takes the release, for the bar the button stays
        # pressed, and the next press or two on the same button of the bar opened nothing
        ("""        acceptedButtons: Qt.RightButton
        acceptedDevices: PointerDevice.Mouse | PointerDevice.TouchPad | PointerDevice.Stylus
        onPressedChanged: if (pressed) contextMenuTimer.start()
""", """        id: rightTapHandler
        acceptedButtons: Qt.RightButton
        acceptedDevices: PointerDevice.Mouse | PointerDevice.TouchPad | PointerDevice.Stylus
        onTapped: contextMenuTimer.start()
        onLongPressed: contextMenuTimer.start()
"""),
        # the picture answers to the press, and doesn't turn pale under the pointer
        ("""            anchors.fill: parent

            active: task.highlighted
            enabled: true
""", """            anchors.fill: parent

            readonly property bool pressed: (leftTapHandler.pressed || rightTapHandler.pressed || menuTapHandler.pressed) && !dragHandler.active
            active: false
            scale: pressed ? 0.92 : 1
            Behavior on scale { NumberAnimation { duration: icon.pressed ? Kirigami.Units.shortDuration / 2 : Kirigami.Units.longDuration; easing.type: Easing.OutCubic } }
"""),
        # The ground of a button is drawn here and not taken from the picture of the theme: it is sharp at every scale of the screen and on every graphics card, and goes from one
        # state to the next without a step. A press shows at once. The pieces "mark-..." of TGOS's picture have the dots alone; another theme has none and draws its own ground.
        ("""        prefix: isHovered ? TaskManagerApplet.TaskTools.taskPrefixHovered(basePrefix, Plasmoid.location) : TaskManagerApplet.TaskTools.taskPrefix(basePrefix, Plasmoid.location)
""", """        readonly property var names: isHovered ? TaskManagerApplet.TaskTools.taskPrefixHovered(basePrefix, Plasmoid.location) : TaskManagerApplet.TaskTools.taskPrefix(basePrefix, Plasmoid.location)
        prefix: [...names.map(name => "mark-" + name), ...names]
        readonly property real ground: !usedPrefix.startsWith("mark-") ? 0 : basePrefix === "attention" ? (isHovered ? 0.3 : 0.22) : basePrefix === "focus" ? (isHovered ? 0.15 : 0.1) : isHovered ? 0.075 : 0
        // The dot says that a window is open, so it comes with the window: it grows out of the edge of the bar.
        readonly property bool marked: basePrefix !== ""
        onMarkedChanged: if (marked) { comes.restart() }
        Component.onCompleted: comes.start()
        transformOrigin: ({ [PlasmaCore.Types.TopEdge]: Item.Top, [PlasmaCore.Types.LeftEdge]: Item.Left, [PlasmaCore.Types.RightEdge]: Item.Right })[Plasmoid.location] ?? Item.Bottom
        ParallelAnimation {
            id: comes
            NumberAnimation { target: frame; property: "opacity"; from: frame.usedPrefix.startsWith("mark-") ? 0 : 1; to: 1; duration: Kirigami.Units.longDuration; easing.type: Easing.OutCubic }
            NumberAnimation { target: frame; property: "scale"; from: frame.usedPrefix.startsWith("mark-") ? 0.4 : 1; to: 1; duration: Kirigami.Units.longDuration; easing.type: Easing.OutCubic }
        }
"""),
        ("""    Loader {
        id: taskProgressOverlayLoader
""", """    Rectangle {
        z: -1
        anchors { fill: frame; topMargin: task.tasksRoot.vertical ? 2 : 4; bottomMargin: anchors.topMargin; leftMargin: task.tasksRoot.vertical ? 4 : 2; rightMargin: anchors.leftMargin }
        radius: 12
        color: frame.basePrefix === "attention" ? Kirigami.Theme.neutralTextColor : Kirigami.Theme.textColor
        opacity: frame.ground + (icon.pressed ? 0.1 : 0)
        Behavior on opacity { enabled: !icon.pressed; NumberAnimation { duration: Kirigami.Units.shortDuration; easing.type: Easing.OutCubic } }
    }

    Loader {
        id: taskProgressOverlayLoader
"""),
        # while a program starts there is the loading circle alone, where the dot will be
        ("            when: task.model.IsLauncher\n", "            when: task.model.IsLauncher || task.model.IsStartup\n"),
        ("                easing.type: Easing.OutQuad\n                duration: Kirigami.Units.longDuration\n", "                easing.type: Easing.OutCubic\n                duration: Kirigami.Units.longDuration\n"),
    ],
    "ToolTipDelegate.qml": [
        # as high as the highest of the windows, which is the one that plays and has the buttons for it, and that need not be the first. One that was closed waits with a height of 0
        ("groupToolTipListView.currentItem?.implicitHeight ?? toolTipDelegate", "Array.from(groupToolTipListView.contentItem.children).reduce((most, window) => Math.max(most, window.height), 0) || toolTipDelegate"),
        # asked again whenever a player comes or goes, and not only for another program
        ("    readonly property Mpris.PlayerContainer playerData: mpris2Source.playerForLauncherUrl(launcherUrl, pidParent)\n", """    property int players: 0
    Connections {
        target: mpris2Source
        function onRowsInserted() { ++toolTipDelegate.players }
        function onRowsRemoved() { ++toolTipDelegate.players }
    }
    readonly property Mpris.PlayerContainer playerData: players >= 0 ? mpris2Source.playerForLauncherUrl(launcherUrl, pidParent) : null
"""),
        ("Kirigami.Units.gridUnit * 16\n", "256\n"),
        ("spacing: Plasmoid.configuration.showToolTips ? Kirigami.Units.gridUnit : 0\n", "spacing: 0\n"),
        ("(toolTipDelegate.tooltipInstanceMaximumWidth + Kirigami.Units.gridUnit) - Kirigami.Units.gridUnit\n", "toolTipDelegate.tooltipInstanceMaximumWidth\n"),
        ("(Plasmoid.configuration.showToolTips ? (toolTipDelegate.tooltipInstanceMaximumWidth / 2 + Kirigami.Units.gridUnit) : Kirigami.Units.gridUnit * 2) - Kirigami.Units.gridUnit\n",
         "(Plasmoid.configuration.showToolTips ? 183 : 40)\n"),
        # as far from the bar as every other pop-up, and from the edges of the screen
        ("maximumWidth: Screen.desktopAvailableWidth - 2 * Kirigami.Units.smallSpacing\n", "maximumWidth: Screen.desktopAvailableWidth - 2 * Kirigami.Units.smallSpacing - 16\n"),
        ("    asynchronous: true\n\n    sourceComponent: isGroup", """    asynchronous: true

    Binding {
        target: toolTipDelegate.Window.window
        property: "margin"
        value: 8
        when: toolTipDelegate.Window.window !== null && "margin" in toolTipDelegate.Window.window
        restoreMode: Binding.RestoreNone
    }

    sourceComponent: isGroup"""),
    ],
    "ContextMenu.qml": [
        ('i18nc("action:inmenu", "&Pin to Task Manager")', "tasks.words.pinBar"),
        ('i18nc("action:inmenu", "Unpin from Task Manager")', "tasks.words.unpinBar"),
        # the settings of the bar are in the menu of the bar
        ('        Component.onCompleted: configureAction = Plasmoid.internalAction("configure")\n', ""),
        ('        Component.onCompleted: editModeAction = Plasmoid.containment.internalAction("configure")\n', ""),
        # "Close" asks the program, and one that hangs doesn't answer (D-583). It stands above "Close", which keeps its place at the end
        ("""    PlasmaExtras.MenuItem {
        id: closeWindowItem
""", """    PlasmaExtras.MenuItem {
        readonly property var processes: menu.processes()
        readonly property string app: menu.get(TaskManager.AbstractTasksModel.AppId) ?? ""
        visible: processes.some(process => tasks.more?.canEnd(process) ?? false)

        text: tasks.more?.word("EndTask") ?? ""
        icon: "process-stop"

        onClicked: {
            if (tasks.groupDialog !== null && tasks.groupDialog.visualParent === menu.visualParent) {
                tasks.groupDialog.visible = false;
            }

            tasks.endTask(processes, app, menu.get(TaskManager.AbstractTasksModel.AppName));
        }
    }

    PlasmaExtras.MenuItem {
        id: closeWindowItem
"""),
        ("    function show(): void {\n", """    // those of its windows: a button can stand for several
    function processes(): var {
        const windows = visualParent ? tasksModel.rowCount(modelIndex) : 0;
        const each = windows > 0 ? Array.from({ length: windows }, (_, i) => tasksModel.makeModelIndex(modelIndex.row, i)) : [modelIndex];
        return [...new Set(each.map(index => tasksModel.data(index, TaskManager.AbstractTasksModel.AppPid)))].filter(process => process > 1);
    }

    function show(): void {
"""),
    ],
    "main.qml": [
        # a program that starts turns a ring for up to 20 s (klaunchrc), and a game is over the whole screen long before
        ("            PlasmaComponents3.BusyIndicator {}\n", "            PlasmaComponents3.BusyIndicator { running: !Standing.covered(Screen) }\n"),
        ("PlasmoidItem {\n    id: tasks\n", 'PlasmoidItem {\n    id: tasks\n    readonly property var words: Words.of(Qt.locale().name, (domain, context, text) => context ? i18ndc(domain, context, text) : i18nd(domain, text))\n'),
        ("import org.kde.plasma.workspace.dbus as DBus\n", 'import org.kde.plasma.workspace.dbus as DBus\nimport org.tgos.look\nimport "words.js" as Words\n'),
        # the program of a pinned button was taken off the PC: all that is left of its name is that of its file, and a press did nothing and said nothing
        ("    signal requestLayout\n", """    signal requestLayout

    // What the menu of a button cannot do in QML. The bar comes up without this module too, and its menu then has no "End Task"
    readonly property QtObject more: {
        try {
            return Qt.createQmlObject("import org.tgos.menus\\nMenus {}", tasks);
        } catch (error) {
            console.warn("tgos taskbar: no \\"End Task\\":", error);
            return null;
        }
    }

    // the bar itself can leave out the windows of another desktop or screen
    Component {
        id: everyWindow
        TaskManager.TasksModel {
            groupMode: TaskManager.TasksModel.GroupDisabled
            sortMode: TaskManager.TasksModel.SortDisabled
        }
    }

    // Other programs are told apart by their name for the system: a game of Steam's can have several processes with windows, and all of them are the game.
    // Other launchers give all their Windows games one name
    function endTask(processes: var, app: string, name: string): void {
        const all = everyWindow.createObject(tasks), roles = TaskManager.AbstractTasksModel, others = [];
        for (let i = 0; i < all.rowCount(); ++i) {
            const index = all.makeModelIndex(i);
            if (all.data(index, roles.AppPid) > 1 && (!app || app === "steam_app_default" || all.data(index, roles.AppId) !== app)) {
                others.push(all.data(index, roles.AppPid));
            }
        }
        all.destroy();
        more.endTask(processes, others, name, tasks.Window.window);
    }

    // The program has ended, but the kernel still holds it, for a graphics card for example. Its window is in the way then, perhaps over the whole screen: down with it to its button, which stays until the program is gone
    Connections {
        target: tasks.more
        function onHeld(processes: var): void {
            const all = everyWindow.createObject(tasks), roles = TaskManager.AbstractTasksModel;
            for (let i = 0; i < all.rowCount(); ++i) {
                const index = all.makeModelIndex(i);
                if (processes.includes(all.data(index, roles.AppPid)) && !all.data(index, roles.IsMinimized)) {
                    all.requestToggleMinimized(index);
                }
            }
            all.destroy();
        }
    }

    function misses(model: var): bool {
        const file = String(model.LauncherUrlWithoutIcon).replace(/^applications:/, "");
        if (!model.IsLauncher || !file.endsWith(".desktop") || model.AppName !== file) {
            return false;
        }
        DBus.SessionBus.asyncCall({
            service: "org.kde.plasmashell", path: "/org/kde/osdService", iface: "org.kde.osdService", member: "showText",
            arguments: [new DBus.string("dialog-information"), new DBus.string(i18nd("kio6", "Could not find the program '%1'", file.slice(0, -8).split(".").pop()))]
        });
        return true;
    }
"""),
        # Meta and the number of the button. KDE's own function for a press is inside its module, so whoever calls it asks first
        ("        const task = taskRepeater.itemAt(index) as Task;\n        if (task) {\n", "        const task = taskRepeater.itemAt(index) as Task;\n        if (task && !misses(task.model)) {\n"),
    ],
    # the sign for sound has a ground of its own: it stands over the corner of a picture of any color
    "AudioStream.qml": [
        ("""    PlasmaExtras.Highlight {
        anchors.fill: audioStreamIcon
        hovered: hoverHandler.hovered || parent.activeFocus
        pressed: tapHandler.pressed
    }
""", """    Rectangle {
        anchors { fill: audioStreamIcon; margins: -3 }
        radius: height / 2
        color: Kirigami.Theme.backgroundColor
        Rectangle {
            anchors.fill: parent
            radius: height / 2
            color: Kirigami.Theme.textColor
            opacity: tapHandler.pressed ? 0.2 : hoverHandler.hovered || audioStreamIconBox.activeFocus ? 0.12 : 0
            Behavior on opacity { NumberAnimation { duration: Kirigami.Units.shortDuration; easing.type: Easing.OutCubic } }
        }
    }
"""),
        ("        height: Math.round(Math.min(parent.height * audioStreamIconBox.indicatorScale, Kirigami.Units.iconSizes.smallMedium))\n", "        height: 14\n"),
        ("        selected: tapHandler.pressed\n", ""),
    ],
    # the dots of several windows make room for the line that shows how far a download is
    "GroupExpanderOverlay.qml": [
        ("    visible: parent.model.IsGroupParent\n", "    visible: parent.model.IsGroupParent && !(parent.smartLauncherItem?.progressVisible ?? false)\n"),
    ],
}
OURS = "ToolTipInstance.qml", "PipeWireThumbnail.qml", "TaskBadgeOverlay.qml", "TaskProgressOverlay.qml"       # files of our own in the place of KDE's


def changed(name: str, text: str) -> str:
    kdes = text
    text = replaced("taskbar.py", name, text, CHANGES.get(name, []))
    # the texts stay in KDE's catalog, whatever the package is called
    now = re.sub(r"\bi18n(c|p|cp)?\((?!\s*\))", lambda m: f'i18nd{m[1] or ""}("{DOMAIN}", ', text)
    # KDE's licenses ask that a changed file says so, with the date
    return now if now == kdes else "// Changed for TGOS on 2026-12-24 while its image was built, by packaging/look/taskbar.py of https://github.com/mattgrass2001-bit/tgos\n" + now


def package(root: Path) -> None:
    program, target = root / PROGRAM, root / PACKAGE
    files = {Path(p).name: x.decode() for p, x in {**resources(program, "Task.qml"), **resources(program, "main.xml")}.items()}
    missing = [n for n in (*CHANGES, *OURS, "config.qml", "main.xml") if n not in files]
    if missing:
        raise SystemExit(f"taskbar.py: KDE's program no longer has {', '.join(missing)}")
    shutil.rmtree(target / "contents", ignore_errors=True)
    for folder in "ui", "config":
        (target / "contents" / folder).mkdir(parents=True)
    for name, text in files.items():
        folder = "config" if name in ("config.qml", "main.xml") else "ui"
        (target / "contents" / folder / name).write_text((HERE / "taskbar" / name).read_text() if name in OURS else changed(name, text))
    shutil.copyfile(root / "usr/share/plasma/plasmoids/org.kde.plasma.kickoff/contents/ui/words.js", target / "contents/ui/words.js")
    about = json.loads((target / "metadata.json").read_text())
    about["X-Plasma-RootPath"] = NAME
    (target / "metadata.json").write_text(json.dumps(about, ensure_ascii=False, indent=4) + "\n")
    link = program.with_name(NAME + ".so")
    link.unlink(missing_ok=True)
    link.symlink_to(program.name)


if __name__ == "__main__":
    package(Path(sys.argv[1]))
