// The colors and corners of the whole system, for a dark room. The colors are those of packaging/look/draw/colors.py (tests/test_console.py compares them), and the
// corners are the desktop's times 2.75, for the distance from a couch.
pragma Singleton
import QtQuick

QtObject {
    readonly property color text: "#f0f2f5"
    readonly property color mute: "#a2a9b5"
    readonly property color panel: "#1a1c21"         // menus, questions
    readonly property color raised: "#2b2f38"        // what can be pressed on them
    readonly property color active: "#79b0f7"
    readonly property color good: "#5cc792"
    readonly property color warn: "#f0b35c"
    readonly property color bad: "#ff8a8a"
    readonly property color blue: "#2468c8"
    readonly property color ink: "#15181d"           // on what the controller is on, which is white
    readonly property color inkMute: "#59616d"
    readonly property color edge: "#1af0f2f5"
    readonly property int big: 44                    // the bar, menus, questions
    readonly property int tile: 32                   // pictures, cards
    readonly property int key: 22                    // buttons, fields, lines
    property string pad: "xbox"                      // whose signs are on the buttons of the controller: xbox, playstation, nintendo (Sign.qml)
}
