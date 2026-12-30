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
    readonly property int gap: 4                     // between two lines of a list
    // four sizes of letters, and only the name of a game is larger (Name.qml)
    readonly property int small: 28
    readonly property int plain: 32
    readonly property int large: 44
    readonly property int title: 56
    // how long things move, in seconds (Spring.qml): a button that is pressed, something that changes its place or size, and something that comes from the side or takes a longer way
    readonly property real press: 0.09
    readonly property real quick: 0.26
    readonly property real slow: 0.32
    property real scale: 1                           // the sheet of 1920 by 1080 points on this screen, in the screen's own points (Main.qml)
    property real dense: 1                           // how many real dots of the screen one point of the sheet has
    function dots(width: real, height: real): size { return Qt.size(Math.max(1, Math.round(width * dense)), Math.max(1, Math.round(height * dense))) }        // the size of a picture that is sharp there. Qt's own answer knows nothing of the sheet
    // The ring between the desktop and console mode, all lengths of it in one place. dial.frag counts in beats: the ring is full after about one of them. A beat is this long, in seconds
    readonly property real beat: 1.75
    readonly property int lit: 1050 * beat           // from the ring's first picture until it opens, in milliseconds
    readonly property int parted: 750 * beat         // it opens
    readonly property int settled: 850 * beat        // and what lies behind it comes to rest
    readonly property int closed: 500 * beat         // on the way back it closes, and cools down from then on
    readonly property int cooled: 950 * beat         // it is out. The desktop isn't shown before that
    property var intro: null                         // the window with the ring, while the way from the desktop is shown (Intro.qml)
    property Item under: null                        // what can be pressed and lies under the arrow of the mouse (Press.qml)
    property real began: 0                           // when the ring began to move
    property string pad: "xbox"                      // whose signs are on the buttons of the controller: xbox, playstation, nintendo, steam, steam-2015 (Sign.qml)
}
