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
    readonly property int room: Screen.height > 0 ? Screen.height - 90 : 600         // what the bar leaves; asked here, because the panel is on no screen yet when it is made
    readonly property bool inBar: Plasmoid.formFactor === PlasmaCore.Types.Horizontal || Plasmoid.formFactor === PlasmaCore.Types.Vertical
    readonly property bool opened: expanded && inBar

    readonly property bool ticking: chosen.showSeconds === 2 || hovered && chosen.showSeconds === 1
    readonly property Time.Clock zoned: Time.Clock { timeZone: root.chosen.lastSelectedTimezone; trackSeconds: root.ticking }
    readonly property Time.Clock here: Time.Clock { trackSeconds: root.ticking }     // without a zone it follows the system's
    readonly property Time.Clock clock: zoned.valid ? zoned : here                    // a place that this system does not know would show the time of London
    readonly property var zones: chosen.selectedTimeZones
    onZonesChanged: if (!zones.includes(chosen.lastSelectedTimezone)) { chosen.lastSelectedTimezone = zones[0] ?? "Local" }        // the one in the bar was taken off the list
    readonly property rect on: Qt.rect(Screen.virtualX, Screen.virtualY, Screen.width, Screen.height)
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
    // another place, and its time with the day when it is not the same one there
    function city(zone: var): string { return Zones.TimeZonesI18n.i18nCity(String(zone.timeZone)) || zone.timeZoneCode }
    // Reckoned from how far that place is ahead. What KDE gives is a time of this PC's own calendar: in the night in which the clocks here skip an hour, that hour comes out as the next one
    function there(zone: var): string {
        const [, sign, hours, minutes] = /([+-])(\d+):(\d+)/.exec(zone.timeZoneOffset) ?? ["", "+", "0", "0"];
        const then = new Date(moment(here.dateTime) + (sign === "-" ? -1 : 1) * (Number(hours) * 60 + Number(minutes)) * 60000);
        const clock = new Date(2000, 0, 1, then.getUTCHours(), then.getUTCMinutes());               // a day without such an hour
        return time(clock, false) + (then.getUTCDate() !== here.dateTime.getDate() ? " " + Qt.locale(Qt.locale().uiLanguages[0]).dayName(then.getUTCDay(), Locale.ShortFormat) : "");
    }
    function moment(tick: date): double { return Date.now() }        // asked with the clock's own time, so that it's asked again at every tick
    function day(date: date): string {
        return chosen.dateFormat === "custom" ? Qt.locale().toString(date, chosen.customDateFormat) : chosen.dateFormat === "isoDate" ? Qt.formatDate(date, Qt.ISODate)
             : date.toLocaleDateString(Qt.locale(), chosen.dateFormat === "longDate" ? Locale.LongFormat : Locale.ShortFormat);
    }

    toolTipMainText: clock.dateTime.toLocaleDateString(Qt.locale(), Locale.LongFormat)
    // the bar has the time already. Seconds stand here for somebody who asked for them, and other places when somebody added some
    toolTipSubText: [chosen.showSeconds === 1 ? time(clock.dateTime, true) : "", ...elsewhere].filter(t => t).join("\n")
    property var elsewhere: []
    Instantiator {
        id: others
        model: root.places.filter(z => z !== root.chosen.lastSelectedTimezone)
        delegate: Zone {
            required property string modelData
            readonly property string said: root.city(this) + "  " + root.there(this)
            timeZone: modelData
            onSaidChanged: tell.restart()
        }
        onObjectAdded: tell.restart()
        onObjectRemoved: tell.restart()
    }
    Timer { id: tell; interval: 0; onTriggered: root.elsewhere = Array.from({ length: others.count }, (_, i) => others.objectAt(i)?.said ?? "") }
    preferredRepresentation: compactRepresentation
    hideOnWindowDeactivate: true
    Plasmoid.backgroundHints: PlasmaCore.Types.StandardBackground | PlasmaCore.Types.ConfigurableBackground

    property bool counted: false
    function count(there: bool): void {
        if (there !== counted) {
            counted = there;
            Store.clocks = there ? [...Store.clocks, root] : Store.clocks.filter(clock => clock !== root);
        }
    }
    onInBarChanged: count(inBar)
    onOpenedChanged: if (opened) { Store.look(root) } else { Store.seen(root) }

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
