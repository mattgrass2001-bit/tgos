// The on-screen keyboard's look. KDE's program asks for the style "Breeze" by name and takes this file from the disk; the letters, languages and rows are its own and Qt's.
import QtQuick
import QtQuick.Shapes
import QtQuick.VirtualKeyboard
import QtQuick.VirtualKeyboard.Styles
import org.kde.kirigami as Kirigami
import org.kde.plasma.keyboard
import org.kde.plasma.keyboard.lib

KeyboardStyle {
    id: look
    readonly property BreezeConstants theme: BreezeConstants        // KDE's list of languages reads it here

    // Three tenths of the screen, so that what is written stays in sight; more on a small screen, where the keys would be too low for a finger
    readonly property real targetKeyboardHeight: Math.min(Math.max(Screen.height * 0.3, 240), Screen.height / 2)
    readonly property real aspectRatio: Math.min(Screen.width / targetKeyboardHeight, PlasmaKeyboardSettings.panelFillScreenWidth ? Infinity : 3)
    keyboardDesignHeight: Screen.width < 500 ? 800 : 700
    keyboardDesignWidth: aspectRatio * keyboardDesignHeight
    // On a wide screen the keys stay together in the middle: nobody writes on keys as long as rulers
    readonly property real side: Math.max(5, (aspectRatio - 4) / 2 * targetKeyboardHeight) / (aspectRatio * targetKeyboardHeight)
    keyboardRelativeLeftMargin: side
    keyboardRelativeRightMargin: side
    keyboardRelativeTopMargin: 5 / targetKeyboardHeight
    keyboardRelativeBottomMargin: 5 / targetKeyboardHeight

    readonly property real letter: 54 * scaleHint        // 25 on a screen of 1080 lines
    readonly property real word: 36 * scaleHint
    readonly property real small: 28 * scaleHint
    readonly property int sign: Math.round(48 * scaleHint)

    component Words: Text {
        textFormat: Text.PlainText
        color: BreezeConstants.ink
        font { family: BreezeConstants.fontFamily; pixelSize: look.word }
        horizontalAlignment: Text.AlignHCenter
        verticalAlignment: Text.AlignVCenter
        renderType: Text.NativeRendering
    }
    component Sign: Kirigami.Icon {
        anchors.centerIn: parent
        width: look.sign
        height: look.sign
        isMask: true
        color: BreezeConstants.ink
    }

    // two signs that no set of icons has under a name of its own, drawn as the others: on a grid of 24, 1.75 thick, with round ends
    component Drawn: Shape {
        id: drawn
        property color color: BreezeConstants.ink
        property alias path: line.path
        anchors.centerIn: parent
        width: 24
        height: 24
        scale: look.sign / 24
        preferredRendererType: Shape.CurveRenderer
        ShapePath { strokeWidth: 1.75; strokeColor: drawn.color; fillColor: "transparent"; capStyle: ShapePath.RoundCap; joinStyle: ShapePath.RoundJoin; PathSvg { id: line } }
    }

    keyboardBackground: Rectangle {
        color: BreezeConstants.ground
        Rectangle { width: parent.width; height: 1; color: BreezeConstants.ink; opacity: 0.1; visible: PlasmaKeyboardSettings.panelFillScreenWidth }        // else it stands free, with the edge of its window
    }

    // the keys
    keyPanel: BreezeKeyPanel {
        id: plain
        readonly property bool settings: control.smallText === "\u2699"        // a gear, which not every font has
        Words {
            anchors { right: parent.right; top: parent.top; margins: 6 }
            visible: plain.control.smallTextVisible && !plain.settings
            text: plain.control.smallText
            color: BreezeConstants.quiet
            font { pixelSize: look.small; capitalization: plain.control.uppercased ? Font.AllUppercase : Font.MixedCase }
        }
        Kirigami.Icon { anchors { right: parent.right; top: parent.top; margins: 6 } width: 16; height: 16; visible: plain.control.smallTextVisible && plain.settings; source: "configure" }
        Words {
            anchors.fill: parent
            anchors.margins: 4
            text: plain.control.displayText
            fontSizeMode: Text.HorizontalFit
            minimumPixelSize: 10
            font { pixelSize: look.letter; capitalization: plain.control.uppercased ? Font.AllUppercase : Font.MixedCase }
        }
    }
    backspaceKeyPanel: BreezeKeyPanel { Drawn { path: "M9 5h11a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H9l-7-7z M12.5 9.5l5 5 M17.5 9.5l-5 5" } }
    languageKeyPanel: BreezeKeyPanel { Sign { source: "globe-symbolic" } }
    hideKeyPanel: BreezeKeyPanel { Sign { source: "input-keyboard-virtual-hide-symbolic" } }
    handwritingKeyPanel: BreezeKeyPanel { Sign { source: keyboard.handwritingMode ? "edit-select-text-symbolic" : "draw-freehand-symbolic" } }
    enterKeyPanel: BreezeKeyPanel {
        id: enter
        // a program can say what the key does there: send, search, go on. Then it is the one that matters
        filled: control.actionId !== EnterKeyAction.None && control.enabled
        Drawn { visible: !enter.filled; path: "M20 4v7a4 4 0 0 1-4 4H4 M9 10l-5 5 5 5" }
        Sign { visible: enter.filled && does.text === ""; color: enter.ink; source: enter.control.actionId === EnterKeyAction.Search ? "search-symbolic" : "checkmark-symbolic" }
        Words { id: does; anchors { fill: parent; margins: 6 } text: enter.filled ? enter.control.displayText : ""; color: enter.ink; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 10 }
    }
    shiftKeyPanel: BreezeKeyPanel {
        Sign {
            source: InputContext.capsLockActive ? "keyboard-caps-locked-symbolic" : "keyboard-caps-disabled-symbolic"
            color: InputContext.capsLockActive || InputContext.shiftActive ? Kirigami.Theme.linkColor : BreezeConstants.ink
        }
    }
    spaceKeyPanel: BreezeKeyPanel {
        Words { anchors { fill: parent; margins: 6 } text: Qt.locale(InputContext.locale).nativeLanguageName; color: BreezeConstants.quiet; elide: Text.ElideRight }
    }
    symbolKeyPanel: BreezeKeyPanel {
        id: symbols
        Words { anchors { fill: parent; margins: 6 } text: symbols.control.displayText; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 10 }
    }
    modeKeyPanel: BreezeKeyPanel {
        id: mode
        Words { anchors { fill: parent; margins: 6 } text: mode.control.displayText; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 10; color: mode.control.mode ? Kirigami.Theme.linkColor : BreezeConstants.ink }
    }
    // where the arrow keys are
    navigationHighlight: Rectangle { color: "transparent"; radius: 12; border { width: 2; color: BreezeConstants.accent } }

    // the letter under the finger, above it
    characterPreviewMargin: 0
    characterPreviewDelegate: Item {
        id: preview
        property string text
        property string flickLeft
        property string flickTop
        property string flickRight
        property string flickBottom
        readonly property var around: [flickLeft, flickTop, flickRight, flickBottom]
        readonly property bool flicks: text !== "" && around.some(one => one !== "") && !around.includes(text)        // Japanese: a stroke to a side writes another one
        BreezePopup {
            anchors { fill: parent; margins: 3 }
            radius: 8
            Words { anchors.centerIn: parent; text: preview.text; font.pixelSize: preview.flicks ? look.word : 70 * look.scaleHint }
            Repeater {
                model: preview.flicks ? 4 : 0
                Words {
                    required property int index
                    x: index === 0 ? 6 : index === 2 ? parent.width - width - 6 : (parent.width - width) / 2
                    y: index === 1 ? 2 : index === 3 ? parent.height - height - 2 : (parent.height - height) / 2
                    text: preview.around[index]
                    color: BreezeConstants.quiet
                    font.pixelSize: look.small
                }
            }
        }
    }

    // lists that open over the keys. The chosen one has the accent, as in the list of candidates
    component Chosen: Rectangle { radius: 8; color: BreezeConstants.accent }
    component Sheet: Item { BreezePopup { anchors { fill: parent; margins: -8 } } }

    alternateKeysListItemWidth: 100 * scaleHint
    alternateKeysListItemHeight: 110 * scaleHint
    alternateKeysListDelegate: Item {
        id: other
        width: look.alternateKeysListItemWidth
        height: look.alternateKeysListItemHeight
        Words { anchors.fill: parent; text: model.text; font.pixelSize: look.letter; color: other.ListView.isCurrentItem ? BreezeConstants.onAccent : BreezeConstants.ink }
    }
    alternateKeysListHighlight: Chosen {}
    alternateKeysListBackground: Sheet {}

    functionPopupListDelegate: Item {
        width: 2 * look.sign + 16
        height: width
        Sign {
            color: parent.ListView.isCurrentItem ? BreezeConstants.onAccent : BreezeConstants.ink
            source: {
                switch (keyboardFunction) {
                case QtVirtualKeyboard.KeyboardFunction.HideInputPanel: return "input-keyboard-virtual-hide-symbolic";
                case QtVirtualKeyboard.KeyboardFunction.ChangeLanguage: return "globe-symbolic";
                case QtVirtualKeyboard.KeyboardFunction.ToggleHandwritingMode: return keyboard.handwritingMode ? "edit-select-text-symbolic" : "draw-freehand-symbolic";
                }
                return "";
            }
        }
    }
    functionPopupListHighlight: Chosen {}
    functionPopupListBackground: Sheet {}

    languagePopupListEnabled: true
    languageListDelegate: SelectionListItem {
        id: language
        width: 340
        height: 40
        Words { anchors { fill: parent; leftMargin: 10; rightMargin: 10 } horizontalAlignment: Text.AlignLeft; text: displayName; elide: Text.ElideRight; color: language.ListView.isCurrentItem ? BreezeConstants.onAccent : BreezeConstants.ink }
    }
    languageListHighlight: Chosen {}
    languageListBackground: Sheet {}

    // the words that the keyboard offers: in a row above the keys, or beside the text. What it would add to the letters written so far is muted
    component Offer: SelectionListItem {
        id: offer
        property real size: look.word
        readonly property bool on: ListView.isCurrentItem
        readonly property int more: Math.max(0, wordCompletionLength)
        readonly property real cursorAnchor: 10 + written.width
        width: written.width + added.width + 20
        Rectangle { anchors { fill: parent; topMargin: 3; bottomMargin: 3 } radius: 8; visible: offer.on; color: BreezeConstants.accent }
        Words { id: written; x: 10; anchors.verticalCenter: parent.verticalCenter; text: display.slice(0, display.length - offer.more); font.pixelSize: offer.size; color: offer.on ? BreezeConstants.onAccent : BreezeConstants.ink }
        Words { id: added; anchors { left: written.right; verticalCenter: parent.verticalCenter } text: display.slice(display.length - offer.more); font.pixelSize: offer.size; color: offer.on ? BreezeConstants.onAccent : BreezeConstants.quiet }
    }
    selectionListHeight: 86 * scaleHint
    selectionListDelegate: Offer {}
    selectionListBackground: Rectangle { color: BreezeConstants.ground }
    selectionListAdd: Transition { NumberAnimation { property: "opacity"; from: 0; to: 1; duration: Kirigami.Units.shortDuration; easing.type: Easing.OutCubic } }
    selectionListRemove: Transition { NumberAnimation { property: "opacity"; to: 0; duration: Kirigami.Units.shortDuration; easing.type: Easing.OutCubic } }
    popupListDelegate: Offer { height: Math.max(32, size + 16); size: Math.max(13, Qt.inputMethod.cursorRectangle.height * 0.7) }
    popupListBackground: BreezePopup { radius: 8 }
    popupListAdd: Transition {}
    popupListRemove: Transition {}

    // writing by hand
    traceInputKeyPanelDelegate: TraceInputKeyPanel {
        id: pad
        traceMargins: 3
        Rectangle {
            anchors { fill: parent; margins: 3 }
            radius: 8
            color: Qt.alpha(BreezeConstants.ink, 0.07)
            Repeater { model: pad.control?.horizontalRulers ?? []; Rectangle { required property real modelData; x: 16; y: Math.round(modelData); width: parent.width - 32; height: 1; color: BreezeConstants.ink; opacity: 0.1 } }
            Repeater { model: pad.control?.verticalRulers ?? []; Rectangle { required property real modelData; x: Math.round(modelData); y: 16; width: 1; height: parent.height - 32; color: BreezeConstants.ink; opacity: 0.1 } }
            Words { x: 16; y: 12; text: Qt.locale(InputContext.locale).nativeLanguageName; color: BreezeConstants.quiet }
        }
    }
    traceCanvasDelegate: TraceCanvas {
        id: stroke
        onAvailableChanged: if (available) {
            const pen = getContext("2d");
            pen.lineWidth = 10 * look.scaleHint;
            pen.lineCap = "round";
            pen.strokeStyle = pen.fillStyle = BreezeConstants.ink;
        }
        autoDestroyDelay: 800
        onTraceChanged: if (trace === null) { opacity = 0 }
        Behavior on opacity { NumberAnimation { duration: Kirigami.Units.longDuration; easing.type: Easing.OutCubic } }
    }

    // the two ends of a chosen piece of text, and the field of a keyboard that fills the screen
    selectionHandle: Rectangle { width: 16; height: 16; radius: 8; color: BreezeConstants.accent }
    fullScreenInputContainerBackground: Rectangle { color: BreezeConstants.ground }
    fullScreenInputBackground: Rectangle { radius: 8; color: Qt.alpha(BreezeConstants.ink, 0.07) }
    fullScreenInputMargins: 8
    fullScreenInputPadding: 10
    fullScreenInputCursor: Rectangle { width: 1; color: BreezeConstants.ink; visible: parent.blinkStatus }
    fullScreenInputFont { family: BreezeConstants.fontFamily; pixelSize: letter }
    fullScreenInputColor: BreezeConstants.ink
    fullScreenInputSelectionColor: BreezeConstants.accent
    fullScreenInputSelectedTextColor: BreezeConstants.onAccent
}
