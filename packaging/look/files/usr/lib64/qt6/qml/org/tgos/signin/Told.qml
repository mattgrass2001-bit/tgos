// The short message for the volume, the brightness and the keyboard's special keys while the screen is locked, as org.kde.plasma.workspace.osd draws it on the desktop.
// kscreenlocker finds it by its name, sets these properties and calls show()
import QtQuick
import QtQuick.Layouts
import org.kde.kirigami as Kirigami
import org.tgos.look

Rectangle {
    id: told
    objectName: "onScreenDisplay"
    property int timeout: 1800
    property var osdValue
    property int osdMaxValue: 100
    property string osdAdditionalText
    property string icon
    property bool showingProgress: false
    readonly property real value: showingProgress ? Number(osdValue) || 0 : 0
    property bool shown: false
    function show(): void { shown = true; end.restart() }

    Kirigami.Theme.inherit: false
    Kirigami.Theme.colorSet: Kirigami.Theme.Complementary
    width: row.implicitWidth + 16
    height: row.implicitHeight + 16
    radius: 16
    color: Kirigami.Theme.backgroundColor
    border { width: 1; color: Qt.alpha(Kirigami.Theme.textColor, 0.1) }
    visible: opacity > 0
    opacity: shown ? 1 : 0
    Behavior on opacity { NumberAnimation { duration: Kirigami.Units.shortDuration; easing.type: Easing.OutCubic } }
    Timer { id: end; interval: told.timeout; onTriggered: told.shown = false }

    RowLayout {
        id: row
        anchors.centerIn: parent
        spacing: 12
        Kirigami.Icon {
            id: sign
            Layout.leftMargin: 10
            Layout.preferredWidth: 22
            Layout.preferredHeight: 22
            source: told.icon
            visible: valid
        }
        Text {
            visible: !told.showingProgress || text !== ""
            Layout.leftMargin: sign.visible ? 0 : 12
            Layout.rightMargin: told.showingProgress ? 0 : 14
            Layout.minimumHeight: 40
            Layout.maximumWidth: 320
            text: (told.showingProgress ? told.osdAdditionalText : told.osdValue) ?? ""
            textFormat: Text.PlainText
            elide: Text.ElideRight
            maximumLineCount: 6
            verticalAlignment: Text.AlignVCenter
            color: Kirigami.Theme.textColor
            font: Kirigami.Theme.defaultFont
            renderType: Text.NativeRendering
        }
        Rectangle {
            id: groove
            visible: told.showingProgress
            Layout.preferredWidth: 200
            Layout.preferredHeight: 4
            Layout.topMargin: 18
            Layout.bottomMargin: 18
            radius: 2
            color: Qt.alpha(Kirigami.Theme.textColor, 0.2)
            Rectangle {
                anchors.left: parent.left
                width: Math.round(groove.width * Math.min(1, told.value / Math.max(1, told.osdMaxValue)))
                height: parent.height
                radius: 2
                color: told.value > 100 ? Kirigami.Theme.neutralTextColor : Kirigami.Theme.highlightColor
            }
        }
        Text {
            visible: told.showingProgress
            Layout.preferredWidth: Math.ceil(widest.advanceWidth)
            Layout.rightMargin: 14
            horizontalAlignment: Text.AlignRight
            text: i18nd("plasma_lookandfeel_org.kde.lookandfeel", "%1%", Math.round(told.value))
            textFormat: Text.PlainText
            color: Kirigami.Theme.textColor
            font { family: Kirigami.Theme.defaultFont.family; pointSize: Kirigami.Theme.defaultFont.pointSize; features: { "tnum": 1 } }
            renderType: Text.NativeRendering
            TextMetrics { id: widest; font: Kirigami.Theme.defaultFont; text: "888 %" }
        }
    }
}
