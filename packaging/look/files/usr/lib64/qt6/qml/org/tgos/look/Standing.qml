// What the parts of the desktop have to know of each other. They all live in one engine, so there is one of this.
pragma Singleton
import QtQuick

QtObject {
    property int bars: 0        // how many bars have the status button: the system tray's own one hides while there is one
    property int open: 0        // how many status panels are open: they show the volume and the brightness themselves
    property var games: []      // the screens (their rectangles) that a window in use covers whole: a game, a film. The status button writes them down (Games.qml)

    // KWin makes a new picture for whatever moves, also for what lies behind a game, and takes the time for it from the game (KI-724). So what turns without an end asks
    // here whether its screen is covered, and stands still for as long. SCREEN is what QtQuick calls Screen in that place.
    function covered(screen): bool { return games.some(at => at.x === screen.virtualX && at.y === screen.virtualY) }
}
