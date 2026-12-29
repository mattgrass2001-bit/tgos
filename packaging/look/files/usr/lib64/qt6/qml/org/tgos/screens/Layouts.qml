// The ways to use two screens, one line for each: in the choice after Meta+P and in the tray. The list and its words come from KDE (kscreen/common/osdaction.cpp).
import QtQuick
import QtQuick.Layouts
import org.kde.kirigami as Kirigami
import org.kde.plasma.components as PlasmaComponents
import org.tgos.look
import "words.js" as Words

ColumnLayout {
    id: layouts
    property var actions: []             // label, iconName and action of each
    property int screens: 2              // KDE's program sets up exactly two, and does nothing at all with three
    property Item marked                 // the line that Enter presses, where the window keeps the place itself
    readonly property var choices: Array.from(actions ?? []).filter(one => one.action !== 0)        // 0 changes nothing
    readonly property var every: [...Array(list.count).keys()].map(i => list.itemAt(i)).filter(line => line !== null)
    property bool still: false           // the space bar presses nothing
    signal chosen(int action)
    signal reached(Item line)

    spacing: 2

    Repeater {
        id: list
        model: layouts.choices
        Line {
            required property var modelData
            Layout.fillWidth: true
            iconName: ({ "osd-sbs-left": "sidebar-expand-left-symbolic", "osd-sbs-sright": "sidebar-expand-right-symbolic" })[modelData.iconName] ?? modelData.iconName + "-symbolic"
            text: Words.label(Qt.locale().name, modelData.label)
            enabled: layouts.screens === 2
            hoverEnabled: enabled
            open: layouts.marked === this
            onActiveFocusChanged: if (activeFocus) { layouts.reached(this) }
            Keys.onSpacePressed: event => event.accepted = layouts.still
            onClicked: layouts.chosen(modelData.action)
            // some languages need more letters than the tray's sheet is wide
            PlasmaComponents.ToolTip.text: text
            PlasmaComponents.ToolTip.visible: hovered && !down && contentItem.implicitWidth > availableWidth + 1
            PlasmaComponents.ToolTip.delay: Kirigami.Units.toolTipDelay
        }
    }

    Text {
        Layout.fillWidth: true
        Layout.margins: 10
        Layout.topMargin: 6
        visible: layouts.screens !== 2
        text: layouts.screens > 2 ? Words.of(Qt.locale().name).many : i18nd("plasma_applet_org.kde.kscreen", "You can only apply a different screen layout when there is more than one display device plugged in.")
        textFormat: Text.PlainText
        color: Kirigami.Theme.disabledTextColor
        font: Fonts.small
        wrapMode: Text.Wrap
        horizontalAlignment: Text.AlignLeft
        renderType: Text.NativeRendering
    }
}
