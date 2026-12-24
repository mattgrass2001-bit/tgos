// The time and the date in the bar, and one panel behind them: what came while nobody looked, and the calendar. The folder has the name of KDE's clock and stands before it:
// the settings of an account are the same, KDE's settings pages still belong to it, and a version without the look has KDE's clock again.
import QtQuick
import org.kde.kirigami as Kirigami
import org.kde.plasma.clock as Time
import org.kde.plasma.core as PlasmaCore
import org.kde.plasma.plasmoid
import org.kde.plasma.private.digitalclock as Zones
import org.tgos.notices

PlasmoidItem {
    id: root

    readonly property var chosen: Plasmoid.configuration
    readonly property real letters: Math.max(1, Kirigami.Theme.defaultFont.pointSize / 10)        // everything grows with them
    readonly property int room: Screen.height > 0 ? Screen.height - 90 : 600         // what the bar leaves; asked here, because the panel is on no screen yet when it is made
    readonly property bool inBar: Plasmoid.formFactor === PlasmaCore.Types.Horizontal || Plasmoid.formFactor === PlasmaCore.Types.Vertical
    readonly property bool opened: expanded && inBar

    readonly property Time.Clock clock: Time.Clock { timeZone: root.chosen.lastSelectedTimezone; trackSeconds: root.chosen.showSeconds === 2 || root.hovered && root.chosen.showSeconds === 1 }
    readonly property Time.Clock here: Time.Clock {}                                  // without a zone it follows the system's
    readonly property bool hovered: compactRepresentationItem?.containsMouse ?? false

    // the places whose time was asked for, without the one that the bar shows
    readonly property var places: Zones.TimeZoneUtils.sortedTimeZones(chosen.selectedTimeZones.filter(z => z === "Local" || z !== String(here.timeZone)))

    // 24 hours or 12: the language says it, or a person
    function form(seconds: bool): string {
        let form = Qt.locale().timeFormat(Locale.ShortFormat).replace(/[.:]?s+/g, "").replace(/\s*t+$/i, "");
        const half = /ap?/i;
        if (chosen.use24hFormat === 2) {
            form = form.replace(/\s*ap?\s*/i, "").replace(/h+/i, "HH");
        } else if (chosen.use24hFormat === 0) {
            form = form.replace(/H+/g, "h");
            if (!half.test(form)) { form += " AP" }
        }
        return seconds ? form.replace(/(m+)/, "$1" + (form.includes(".") && !form.includes(":") ? "." : ":") + "ss") : form;
    }
    function time(date: date, seconds: bool): string { return Qt.locale().toString(date, form(seconds)) }
    function day(date: date): string {
        return chosen.dateFormat === "custom" ? Qt.locale().toString(date, chosen.customDateFormat) : chosen.dateFormat === "isoDate" ? Qt.formatDate(date, Qt.ISODate)
             : date.toLocaleDateString(Qt.locale(), chosen.dateFormat === "longDate" ? Locale.LongFormat : Locale.ShortFormat);
    }

    toolTipMainText: clock.dateTime.toLocaleDateString(Qt.locale(), Locale.LongFormat)
    toolTipSubText: time(clock.dateTime, chosen.showSeconds > 0)
    preferredRepresentation: compactRepresentation
    hideOnWindowDeactivate: !chosen.pin
    Plasmoid.backgroundHints: PlasmaCore.Types.ShadowBackground | PlasmaCore.Types.ConfigurableBackground

    property bool counted: false
    function count(there: bool): void {
        if (there !== counted) {
            counted = there;
            Store.places += there ? 1 : -1;
        }
    }
    onInBarChanged: count(inBar)
    onOpenedChanged: if (!opened) { Store.seen() }
    Connections {
        target: Store
        function onWanted() { if (root.inBar && !root.expanded) { root.expanded = true } }
    }

    Plasmoid.contextualActions: [ PlasmaCore.Action { id: copy; text: i18nd("plasma_applet_org.kde.plasma.digitalclock", "Copy to Clipboard"); icon.name: "edit-copy" } ]
    Connections {
        target: Plasmoid
        function onContextualActionsAboutToShow() {
            Zones.ClipboardMenu.secondsIncluded = root.chosen.showSeconds === 2;
            Zones.ClipboardMenu.timezone = root.clock.timeZone;
        }
    }

    compactRepresentation: Button { clock: root }
    fullRepresentation: Day { clock: root }

    Component.onCompleted: {
        Zones.ClipboardMenu.setupMenu(copy);
        count(inBar);
    }
    Component.onDestruction: count(false)
}
