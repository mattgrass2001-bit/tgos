// The text of an entry as a code that a phone's camera reads. Black on white in the dark look too: many cameras read nothing else
import QtQuick
import org.kde.kirigami as Kirigami
import org.kde.kquickcontrolsaddons as Extra
import org.kde.prison as Prison
import org.tgos.look

Page {
    id: page
    property alias text: code.content
    readonly property bool works: code.implicitWidth > 0 && code.implicitHeight > 0 && code.implicitWidth <= code.width && code.implicitHeight <= code.height
    property bool titled: true
    property bool copied: false
    signal back

    fromSide: 24
    implicitHeight: paper.y + width + 8 + 40
    onTextChanged: copied = false
    function take(): void { copied = false; (titled ? button : page).forceActiveFocus() }
    function copy(): void { if (works) { code.grabToImage(result => { system.content = result.image; copied = true }) } }

    Extra.Clipboard { id: system }

    Head {
        id: head
        width: parent.width
        visible: page.titled
        title: Say.it(i18nd("klipper", "QR Code"))
        onBack: page.back()
        Push {
            id: button
            enabled: page.works
            text: i18ndc("plasma_applet_org.kde.plasma.notifications", "@action:inmenu", "Copy")
            onClicked: page.copy()
        }
    }
    Shortcut { sequences: [StandardKey.Copy]; enabled: page.here && page.works; onActivated: page.copy() }

    Rectangle {
        id: paper
        readonly property real side: Math.floor(Math.min(page.width, page.height - y - 48))
        anchors { top: head.bottom; topMargin: page.titled ? 4 : 0; horizontalCenter: parent.horizontalCenter }
        width: side
        height: side
        radius: 8
        color: "white"
        opacity: page.works ? 1 : 0          // and not invisible: then it would draw no new one either

        Prison.Barcode {
            id: code
            anchors { fill: parent; margins: 4 }     // the code brings its own white edge
            barcodeType: Prison.Barcode.QRCode
            Accessible.role: Accessible.Graphic
            Accessible.name: Say.it(i18nd("klipper", "QR Code"))
            Drag.dragType: Drag.Automatic
            Drag.supportedActions: Qt.CopyAction
            HoverHandler { enabled: page.works; cursorShape: Qt.OpenHandCursor }
            DragHandler {
                id: hand
                target: null
                enabled: page.works
                onActiveChanged: {
                    if (!active) { code.Drag.active = false; return }
                    code.grabToImage(result => {
                        code.Drag.imageSource = result.url;
                        code.Drag.mimeData = { "image/png": result.image };
                        code.Drag.active = hand.active;
                    });
                }
            }
        }
    }
    Text {
        id: note
        anchors { left: parent.left; right: parent.right; leftMargin: 10; rightMargin: 10; top: page.works ? paper.bottom : head.bottom; topMargin: 8 }
        text: !page.works ? Say.it(i18nd("klipper", "Creating QR code failed")) : page.copied ? Say.it(i18ndc("klipper", "@info:status", "An image of the QR code has been copied to clipboard")) : page.text.slice(0, 200).replace(/\s+/g, " ").trim()
        textFormat: Text.PlainText
        color: Kirigami.Theme.disabledTextColor
        font: Fonts.small
        wrapMode: Text.WrapAtWordBoundaryOrAnywhere
        maximumLineCount: 2
        elide: Text.ElideRight
        horizontalAlignment: page.works ? Text.AlignHCenter : Text.AlignLeft
        renderType: Text.NativeRendering
    }
}
