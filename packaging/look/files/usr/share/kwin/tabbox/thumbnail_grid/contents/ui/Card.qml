// One window: its picture, and below it the sign of its program and its name.
import QtQuick
import org.kde.kirigami as Kirigami
import org.kde.kwin as KWin
import org.tgos.look

Item {
    id: card
    required property string caption
    required property var icon
    required property var windowId
    required property bool minimized
    required property bool closeable
    property bool chosen: false
    property bool seen: true
    property bool pointed: true          // the pointer has moved since the panel opened: below a resting pointer nothing answers
    property int nameHeight: 22
    readonly property string name: caption || thumbnail.client?.resourceName || ""
    signal clicked()
    signal closes()

    focus: chosen
    Accessible.role: Accessible.ListItem
    Accessible.name: name
    Accessible.selectable: true
    Accessible.selected: chosen
    Accessible.focusable: true
    Accessible.focused: chosen
    Accessible.onPressAction: clicked()

    Press { anchors.fill: parent; radius: 8; hovered: card.pointed && over.hovered; pressed: mouse.pressed }

    // the choice changes in the next picture, however fast somebody goes through the windows
    Rectangle { anchors.fill: parent; visible: card.chosen; radius: 8; color: Kirigami.Theme.textColor; opacity: 0.12 }
    Rectangle { anchors.fill: parent; visible: card.chosen; radius: 8; color: "transparent"; border { width: 2; color: Kirigami.Theme.highlightColor } }

    HoverHandler { id: over }
    MouseArea {
        id: mouse
        anchors.fill: parent
        onClicked: card.clicked()
    }

    Item {
        id: place
        x: 8
        y: 8
        width: card.width - 16
        height: card.height - card.nameHeight - 24

        // for a window that KWin has no picture of, which happens with one that was minimized all the time
        Kirigami.Icon { anchors.centerIn: parent; visible: card.minimized; width: 48; height: 48; source: card.icon }

        Item {
            id: picture
            // never larger than the window itself
            readonly property real part: Math.min(1, place.width / Math.max(1, thumbnail.implicitWidth), place.height / Math.max(1, thumbnail.implicitHeight))
            anchors.centerIn: parent
            width: Math.max(1, Math.round(thumbnail.implicitWidth * part))
            height: Math.max(1, Math.round(thumbnail.implicitHeight * part))
            // drawn twice as large and then made smaller, or the letters in it would flicker
            layer { enabled: true; smooth: true; mipmap: true; textureSize: Qt.size(width * 2 * Screen.devicePixelRatio, height * 2 * Screen.devicePixelRatio) }
            // the round corners, and a line, or a window in the color of the panel would have no edge
            layer.effect: Kirigami.ShadowedTexture { radius: 8; border { width: thumbnail.implicitWidth > 0 ? 1 : 0; color: Qt.alpha(Kirigami.Theme.textColor, 0.10) } }

            KWin.WindowThumbnail { id: thumbnail; anchors.fill: parent; wId: card.windowId; visible: card.seen }
        }

        // for the pointer only: with the keyboard a window is closed with Alt+F4. Made when it is needed, because the panel has to be there at once.
        Loader {
            anchors { right: parent.right; top: parent.top; margins: 8 }
            active: card.closeable && card.pointed && over.hovered
            sourceComponent: Rectangle {
                // on a ground of its own: the picture below can have any color
                implicitWidth: cross.implicitWidth
                implicitHeight: cross.implicitHeight
                radius: 8
                color: Kirigami.Theme.backgroundColor
                Push {
                    id: cross
                    implicitHeight: 32
                    iconSize: 16
                    iconName: "window-close-symbolic"
                    text: i18ndc("kwin", "@info:tooltip as in: 'close this window'", "Close window")
                    framed: true
                    focusPolicy: Qt.NoFocus
                    onClicked: card.closes()
                }
            }
        }
    }

    Row {
        anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom; bottomMargin: 8 }
        height: card.nameHeight
        spacing: 6
        LayoutMirroring.enabled: Application.layoutDirection === Qt.RightToLeft

        Kirigami.Icon { anchors.verticalCenter: parent.verticalCenter; width: 22; height: 22; source: card.icon }
        Text {
            anchors.verticalCenter: parent.verticalCenter
            width: Math.min(implicitWidth, card.width - 16 - 28)
            text: card.name
            textFormat: Text.PlainText
            elide: Text.ElideRight
            maximumLineCount: 1
            color: Kirigami.Theme.textColor
            font: Kirigami.Theme.defaultFont
            renderType: Text.NativeRendering
        }
    }
}
