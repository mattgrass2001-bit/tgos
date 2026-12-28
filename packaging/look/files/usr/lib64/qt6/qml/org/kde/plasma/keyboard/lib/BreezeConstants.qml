// The colors and measures of the on-screen keyboard, under the name that KDE's program asks for. Its own window and its list of languages, which are inside the program,
// read keyboardBackgroundColor, fontFamily, buttonRadius, popupHighlightColor and popupHighlightBorderColor.
pragma Singleton
import QtQuick
import org.kde.kirigami as Kirigami

QtObject {
    readonly property string fontFamily: Kirigami.Theme.defaultFont.family
    readonly property color ground: Kirigami.Theme.backgroundColor
    readonly property color ink: Kirigami.Theme.textColor
    readonly property color quiet: Kirigami.Theme.disabledTextColor
    readonly property color accent: Kirigami.Theme.highlightColor
    readonly property color onAccent: Kirigami.Theme.highlightedTextColor
    readonly property color keyboardBackgroundColor: ground
    readonly property color popupHighlightColor: Qt.alpha(ink, 0.12)
    readonly property color popupHighlightBorderColor: accent
    readonly property real buttonRadius: 8
}
