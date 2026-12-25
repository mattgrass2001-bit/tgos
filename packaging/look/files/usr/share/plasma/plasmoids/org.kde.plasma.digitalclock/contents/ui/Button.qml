// The time in the bar, with the date beside it, below it, or without it, as a person set it. A bell stands before it while there is something that nobody has seen.
import QtQuick
import QtQuick.Layouts
import QtQuick.Shapes
import org.kde.kirigami as Kirigami
import org.kde.plasma.core as PlasmaCore
import org.kde.plasma.plasmoid
import org.kde.plasma.private.digitalclock as Zones
import org.tgos.look
import org.tgos.notices

MouseArea {
    id: button
    required property var clock
    readonly property var chosen: clock.chosen
    readonly property bool upright: Plasmoid.formFactor === PlasmaCore.Types.Vertical
    readonly property bool free: Plasmoid.formFactor !== PlasmaCore.Types.Vertical && Plasmoid.formFactor !== PlasmaCore.Types.Horizontal
    readonly property int thick: upright ? width : height
    readonly property int length: (upright ? parts.implicitHeight : parts.implicitWidth) + 24                  // 10 beside the letters, and 2 to the next button
    readonly property bool beside: !upright && !free && (chosen.dateDisplayFormat === 1 || chosen.dateDisplayFormat === 0 && height < 2.6 * letters.height)

    // What the look itself wrote is no choice of a person's: such a clock follows the system's letters
    readonly property bool own: !chosen.autoFontAndSize && !(chosen.fontFamily === "Adwaita Sans" && chosen.fontSize === 10 && chosen.fontWeight === 400)
    // "tnum" is digits of one width: the clock does not twitch
    readonly property font face: Qt.font(Object.assign({ features: { "tnum": 1 } }, own ? { family: chosen.fontFamily || Kirigami.Theme.defaultFont.family, pointSize: Math.max(6, chosen.fontSize),
                                                       weight: chosen.boldText ? 700 : chosen.fontWeight >= 100 ? chosen.fontWeight : 400, italic: chosen.italicText }
                                                     : { family: Kirigami.Theme.defaultFont.family, pointSize: Kirigami.Theme.defaultFont.pointSize }))
    FontMetrics { id: letters; font: button.face }
    // An upright bar is narrow: each word gets a line, and the longest one says how large the letters can be
    readonly property real narrow: upright ? Math.min(1, (thick - 8) / Math.max(1, ...(time + " " + date).split(/\s+/).map(word => letters.advanceWidth(word)))) : 1
    // on the desktop the time is as large as its place: a row for the date, half as high, is below it
    readonly property real wide: free && !own ? Math.max(1, Math.min((width - 20) / Math.max(1, letters.advanceWidth(time), letters.advanceWidth(date) / 2), (height - 8) / (letters.height * (date !== "" ? 1.5 : 1)))) : 1
    readonly property font large: Qt.font({ features: { "tnum": 1 }, family: face.family, pointSize: Math.max(6, Math.floor(face.pointSize * narrow * wide * 2) / 2), weight: face.weight, italic: face.italic })
    readonly property font small: Qt.font({ features: { "tnum": 1 }, family: face.family, pointSize: Math.max(6, wide > 1 ? large.pointSize / 2 : large.pointSize - 1), weight: face.weight, italic: face.italic })

    Layout.minimumWidth: upright ? 0 : free ? 60 : length
    Layout.preferredWidth: upright ? -1 : length
    Layout.maximumWidth: upright || free ? Infinity : length
    Layout.minimumHeight: upright ? length : free ? 40 : 0
    Layout.preferredHeight: upright || free ? length : -1
    Layout.maximumHeight: upright ? length : Infinity

    property bool wasExpanded: false
    property int turned: 0
    hoverEnabled: true
    activeFocusOnTab: true
    acceptedButtons: Qt.LeftButton | (Zones.ApplicationIntegration.calendarInstalled ? Qt.MiddleButton : 0)
    Accessible.role: Accessible.Button
    Accessible.name: clock.time(clock.clock.dateTime, chosen.showSeconds > 0) + ", " + clock.toolTipMainText
    Accessible.description: [Store.unread > 0 ? i18ndp("plasma_applet_org.kde.plasma.notifications", "%1 unread notification", "%1 unread notifications", Store.unread) : "",
                             Store.away > 0 ? i18ndp("plasma_applet_org.kde.plasma.notifications", "%1 running job (%2%)", "%1 running jobs (%2%)", Store.away, Store.percent) : ""].filter(t => t).join(", ")
    Accessible.onPressAction: clock.expanded = !clock.expanded
    Keys.onReturnPressed: clock.expanded = !clock.expanded
    Keys.onEnterPressed: clock.expanded = !clock.expanded
    Keys.onSpacePressed: clock.expanded = !clock.expanded

    onPressed: wasExpanded = clock.expanded
    onClicked: mouse => { if (mouse.button === Qt.MiddleButton) { Zones.ApplicationIntegration.launchCalendar() } else { clock.expanded = !wasExpanded } }
    onWheel: wheel => {
        const zones = chosen.selectedTimeZones;
        if (!chosen.wheelChangesTimezone || zones.length < 2) {
            return;
        }
        turned += (wheel.inverted ? -1 : 1) * (wheel.angleDelta.y || -wheel.angleDelta.x);
        const steps = Math.trunc(turned / 120);
        if (steps !== 0) {
            turned -= steps * 120;
            chosen.lastSelectedTimezone = zones[((zones.indexOf(chosen.lastSelectedTimezone) - steps) % zones.length + zones.length) % zones.length];
        }
    }

    readonly property string zone: {
        const format = chosen.displayTimezoneFormat, shown = chosen.showLocalTimezone || chosen.lastSelectedTimezone !== "Local";
        return !shown ? "" : format === 1 ? Zones.TimeZonesI18n.i18nCity(String(clock.clock.timeZone)) : format === 2 ? clock.clock.timeZoneOffset : clock.clock.timeZoneCode;
    }
    readonly property string time: clock.time(clock.clock.dateTime, chosen.showSeconds === 2) + (zone ? " " + zone : "")
    readonly property string date: chosen.showDate ? clock.day(clock.clock.dateTime) : ""

    component Words: Text {
        color: Kirigami.Theme.textColor
        font: button.large
        textFormat: Text.PlainText
        horizontalAlignment: Text.AlignHCenter
        renderType: Text.NativeRendering
        wrapMode: button.upright ? Text.WordWrap : Text.NoWrap
    }

    Press {
        anchors.centerIn: parent
        width: button.upright ? button.thick - 8 : parent.width - 4
        height: button.upright ? parent.height - 4 : button.thick - 8
        radius: 12
        hovered: button.containsMouse
        pressed: button.pressed
        chosen: button.activeFocus
        visible: !button.free
    }

    GridLayout {
        id: parts
        anchors.centerIn: parent
        flow: button.upright ? GridLayout.TopToBottom : GridLayout.LeftToRight
        rows: button.upright ? -1 : 1
        columns: button.upright ? 1 : -1
        rowSpacing: 4
        columnSpacing: 8
        scale: button.pressed ? 0.92 : 1
        Behavior on scale { NumberAnimation { duration: button.pressed ? Kirigami.Units.shortDuration / 2 : Kirigami.Units.longDuration; easing.type: Easing.OutCubic } }

        Kirigami.Icon {
            readonly property int size: button.thick >= 40 ? 22 : 16
            Layout.alignment: Qt.AlignCenter
            visible: !button.free && (Store.quiet || Store.unread > 0)
            source: Store.quiet ? "notifications-disabled-symbolic" : "notification-active-symbolic"
            implicitWidth: size
            implicitHeight: size
        }
        // how far a copy job is whose card was put away
        Shape {
            id: ring
            readonly property int size: button.thick >= 40 ? 22 : 16
            Layout.alignment: Qt.AlignCenter
            visible: !button.free && Store.away > 0
            implicitWidth: size
            implicitHeight: size
            preferredRendererType: Shape.CurveRenderer
            component Arc: ShapePath {
                id: arc
                property real part: 1
                strokeWidth: 2
                fillColor: "transparent"
                capStyle: ShapePath.RoundCap
                PathAngleArc { centerX: ring.size / 2; centerY: ring.size / 2; radiusX: ring.size / 2 - 3; radiusY: radiusX; startAngle: -90; sweepAngle: 360 * arc.part }
            }
            Arc { strokeColor: Qt.alpha(Kirigami.Theme.textColor, 0.2) }
            Arc { strokeColor: Kirigami.Theme.highlightColor; part: Math.max(0.02, Store.percent / 100) }
        }
        Words {
            visible: button.beside && button.date !== ""
            text: button.date
        }
        ColumnLayout {
            spacing: 0
            Words {
                Layout.alignment: Qt.AlignHCenter
                Layout.preferredWidth: button.upright ? button.thick - 8 : -1
                text: button.time
            }
            Words {
                Layout.alignment: Qt.AlignHCenter
                Layout.preferredWidth: button.upright ? button.thick - 8 : -1
                visible: !button.beside && button.date !== ""
                font: button.small
                color: Kirigami.Theme.disabledTextColor
                text: button.date
            }
        }
    }
}
