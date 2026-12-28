// Writing Chinese, Japanese and Korean: the signs of the input method in the bar, and the list of words to choose from beside the text (Candidates.qml).
// KDE's program behind this item talks to the input method. The folder has the name of KDE's item and stands before it: a version without the look has KDE's again, with the same settings.
import QtQuick
import QtQuick.Layouts
import org.kde.kirigami as Kirigami
import org.kde.plasma.core as PlasmaCore
import org.kde.plasma.extras as Extras
import org.kde.plasma.plasmoid
import org.tgos.look
import plasma.applet.org.kde.plasma.kimpanel as Kde

PlasmoidItem {
    id: root

    readonly property var chosen: Plasmoid.configuration
    readonly property bool upright: Plasmoid.formFactor === PlasmaCore.Types.Vertical
    readonly property bool turned: !upright && Application.layoutDirection === Qt.RightToLeft

    // as the signs of the tray beside it
    readonly property int thick: upright ? width : height
    readonly property int size: chosen.scaleIconsToFit ? Math.max(16, Kirigami.Units.iconSizes.roundedIconSize(thick - 12)) : thick >= 40 ? 22 : 16
    readonly property int cell: size + 10
    readonly property int rows: Math.max(1, Math.min(chosen.scaleIconsToFit ? 1 : Math.floor(thick / 36), signs.length))
    readonly property int wanted: Math.ceil(signs.length / rows) * cell

    // each one: key, label, icon, tip, hint
    readonly property var all: Array.from(method.properties)
    readonly property var hidden: all.filter(sign => chosen.hiddenList.includes(sign.key))
    readonly property var signs: hidden.length > 0 && hidden.length === all.length
        ? [{ key: "", label: Plasmoid.title, icon: "draw-freehand-symbolic", tip: "", hint: "" }]        // else nothing could be shown again
        : all.filter(sign => !hidden.includes(sign))

    Layout.minimumWidth: upright ? 16 : wanted
    Layout.minimumHeight: upright ? wanted : 16
    Layout.preferredWidth: upright ? width : wanted
    Layout.preferredHeight: upright ? wanted : height
    preferredRepresentation: fullRepresentation

    fullRepresentation: Item {
        Repeater {
            model: root.signs.length        // and not the list: a sign that only changes stays, and keeps the pointer
            Sign {
                required property int index
                readonly property int along: Math.floor(index / root.rows) * root.cell
                readonly property real across: (index % root.rows) * root.thick / root.rows
                home: root
                sign: root.signs[index] ?? null
                x: root.upright ? across : root.turned ? parent.width - along - width : along
                y: root.upright ? along : across
                width: root.upright ? root.thick / root.rows : root.cell
                height: root.upright ? root.cell : root.thick / root.rows
            }
        }
    }

    Kde.Kimpanel {
        id: method
        onMenuTriggered: lines => root.menu(root.asked ?? root, Array.from(lines).map(line => ({ text: line.label, icon: line.icon, checked: line.hint === "checked", does: () => method.triggerProperty(line.key) })))
    }
    Candidates { method: method }

    property Item asked: null            // the sign that was pressed last: the input method answers with a menu for it
    function press(at: Item, key: string): void {
        asked = at;
        if (key !== "") { method.triggerProperty(key) }
    }
    function hide(key: string, hidden: bool): void {
        const others = Array.from(chosen.hiddenList).filter(one => one !== key);
        chosen.hiddenList = hidden ? [...others, key] : others;
    }
    function offer(at: Item, sign: var): void {
        const settings = Plasmoid.internalAction("configure");
        menu(at, [
            { text: i18ndc("kcm_about-distro", "@action:button show a hidden entry in an overlay", "Show"), only: hidden.length > 0, more: hidden.map(one => ({ text: one.label, icon: one.icon, does: () => hide(one.key, false) })) },
            { separator: true, only: hidden.length > 0 },
            { text: i18nd("libkicker", "Hide %1", sign.label), only: sign.key !== "", does: () => hide(sign.key, true) },
            { text: Say.it(i18ndc("plasma_applet_org.kde.plasma.kimpanel", "@action:inmenu", "Configure Input Method")), icon: "configure", does: () => method.configure() },
            { text: Say.it(i18ndc("plasma_applet_org.kde.plasma.kimpanel", "@action:inmenu", "Reload Config")), icon: "view-refresh", does: () => method.reloadConfig() },
            { text: Say.it(i18ndc("plasma_applet_org.kde.plasma.kimpanel", "@action:inmenu", "Exit Input Method")), icon: "application-exit", does: () => method.exit() },
            { text: settings?.text ?? "", icon: settings?.icon ?? "", only: settings?.enabled ?? false, does: () => settings.trigger() },
        ].filter(line => line.only !== false));
    }

    property Extras.Menu last: null
    Component {
        id: kind
        Extras.Menu {
            placement: Plasmoid.location === PlasmaCore.Types.LeftEdge ? Extras.Menu.RightPosedTopAlignedPopup : Plasmoid.location === PlasmaCore.Types.RightEdge ? Extras.Menu.LeftPosedTopAlignedPopup
                     : Plasmoid.location === PlasmaCore.Types.TopEdge ? Extras.Menu.BottomPosedLeftAlignedPopup : Extras.Menu.TopPosedLeftAlignedPopup
        }
    }
    Component { id: entry; Extras.MenuItem {} }
    function fill(menu: Extras.Menu, lines: var): void {
        for (const line of lines) {
            const item = entry.createObject(menu, { text: line.text ?? "", icon: line.icon ?? "", separator: line.separator ?? false, checkable: line.checked ?? false, checked: line.checked ?? false, enabled: line.enabled ?? true });
            if (line.does) { item.clicked.connect(line.does) }
            menu.addMenuItem(item);
            if (line.more) { fill(kind.createObject(menu, { visualParent: item.action }), line.more) }
        }
    }
    function menu(at: Item, lines: var): void {
        last?.destroy();
        last = kind.createObject(root, { visualParent: at });
        fill(last, lines.length > 0 ? lines : [{ text: i18nd("gtk30", "Empty"), enabled: false }]);
        last.openRelative();
    }
}
