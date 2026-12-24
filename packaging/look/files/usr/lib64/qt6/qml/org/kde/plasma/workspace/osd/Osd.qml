// The short message for the volume, the brightness and the keyboard's special keys, in the place of KDE's (org.kde.plasma.workspace.osd, called by plasmashell's shell/osd.cpp).
// Plasma sets the properties, `visible` last, and hides it after `timeout`. It always has the same width, so nothing jumps while a key is held.
import QtQuick
import QtQuick.Layouts
import org.kde.kirigami as Kirigami
import org.kde.plasma.components as PlasmaComponents
import org.kde.plasma.workspace.osd
import org.tgos.look

QtObject {
    id: osd
    property int timeout: 1800
    property var osdValue
    property int osdMaxValue: 100
    property string osdAdditionalText
    property string icon
    property bool showingProgress: false
    property bool visible: false
    readonly property real value: showingProgress ? Number(osdValue) || 0 : 0

    // whoever moves a slider in the status panel sees it move there
    readonly property bool wanted: visible && !(showingProgress && Standing.open > 0)

    readonly property OsdWindow window: OsdWindow {
        id: window
        visible: osd.wanted
        width: row.implicitWidth + leftPadding + rightPadding
        height: row.implicitHeight + topPadding + bottomPadding
        LayoutMirroring.enabled: Application.layoutDirection === Qt.RightToLeft
        LayoutMirroring.childrenInherit: true

        mainItem: RowLayout {
            id: row
            spacing: 12

            Kirigami.Icon {
                id: sign
                Layout.leftMargin: 10
                Layout.preferredWidth: 22
                Layout.preferredHeight: 22
                source: osd.icon + (Application.layoutDirection === Qt.RightToLeft ? "-rtl" : "")
                visible: valid
            }
            PlasmaComponents.Label {
                visible: !osd.showingProgress
                Layout.minimumWidth: 160
                Layout.maximumWidth: Math.min(480, window.screen ? window.screen.width / 2 : 480)
                Layout.minimumHeight: 40
                Layout.leftMargin: sign.visible ? 0 : 12
                Layout.rightMargin: 14
                text: osd.showingProgress ? "" : osd.osdValue ?? ""
                textFormat: Text.PlainText
                elide: Text.ElideRight
                maximumLineCount: 6                 // the brightness comes with a line for each screen
                verticalAlignment: Text.AlignVCenter
            }
            ColumnLayout {
                visible: osd.showingProgress
                spacing: 6
                Layout.preferredWidth: 200
                Layout.minimumHeight: 40
                PlasmaComponents.Label {
                    visible: text !== ""
                    Layout.fillWidth: true
                    Layout.topMargin: 6
                    text: osd.osdAdditionalText
                    textFormat: Text.PlainText
                    elide: Text.ElideRight
                    font: Kirigami.Theme.smallFont
                    color: Kirigami.Theme.disabledTextColor
                }
                Rectangle {
                    id: groove
                    Layout.fillWidth: true
                    Layout.preferredHeight: 4
                    Layout.bottomMargin: osd.osdAdditionalText !== "" ? 10 : 0
                    radius: height / 2
                    color: Qt.alpha(Kirigami.Theme.textColor, 0.2)
                    Rectangle {
                        anchors.left: parent.left
                        width: Math.round(groove.width * Math.min(1, osd.value / Math.max(1, osd.osdMaxValue)))
                        height: parent.height
                        radius: height / 2
                        color: osd.value > 100 ? Kirigami.Theme.neutralTextColor : Kirigami.Theme.highlightColor
                        Behavior on width { enabled: window.visible; NumberAnimation { duration: Kirigami.Units.shortDuration; easing.type: Easing.OutCubic } }
                    }
                }
            }
            PlasmaComponents.Label {
                visible: osd.showingProgress
                Layout.preferredWidth: Math.ceil(widest.advanceWidth)
                Layout.rightMargin: 14
                horizontalAlignment: Text.AlignRight
                text: i18nc("Percentage value", "%1%", Math.round(osd.value))
                textFormat: Text.PlainText
                font.features: ({ "tnum": 1 })
                TextMetrics { id: widest; font: Kirigami.Theme.defaultFont; text: i18nc("Percentage value", "%1%", 888) }
            }
        }
    }
}
