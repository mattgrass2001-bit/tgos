// What stays when the home screen, the page of a game and the start of it take each other's place: the picture of the game and its name. The pages lay only their own things over it.
import QtQuick

Item {
    id: scene
    property var game: null              // what the page is about; null: nothing yet
    property string place: "home"        // the page. Two of them have their own ground, through which no other name may show while they come
    property string image
    property bool calm: false
    property real zoom: 1                // of the picture, on the way in and out of console mode
    property var shown: null             // what the name says now: it follows when the controller has rested for a moment, so nothing flickers while somebody runs along the row
    readonly property real said: words.opacity
    readonly property alias picture: back
    readonly property int foot: 386      // from the bottom of the screen to the name, on every page
    function same(a: var, b: var): bool { return a === b || !!a && !!b && (a.id ?? a.page) === (b.id ?? b.page) }        // the same game after its list was read anew

    onGameChanged: if (same(game, shown)) { shown = game } else if (place === "home") { swap.restart() } else { swap.stop(); shown = game }
    Component.onCompleted: shown = game
    Timer { id: swap; interval: 70; onTriggered: scene.shown = scene.game }

    Backdrop { id: back; anchors.fill: parent; scale: scene.zoom; calm: scene.calm; now: scene.place !== "home" && scene.place !== "settings"; image: scene.image }
    Rectangle {
        anchors.fill: parent
        gradient: Gradient { GradientStop { position: 0.38; color: "#0004060a" } GradientStop { position: 0.7; color: "#7804060a" } GradientStop { position: 1; color: "#e004060a" } }
    }
    Rectangle {
        anchors.fill: parent
        gradient: Gradient { orientation: Gradient.Horizontal; GradientStop { position: 0; color: "#a604060a" } GradientStop { position: 0.56; color: "#0004060a" } }
    }
    Rectangle { anchors.fill: parent; color: "#04060a"; opacity: 0.36 * dusk.value; visible: opacity > 0; Spring { id: dusk; target: scene.place === "starting" ? 1 : 0; response: 0.5; calm: scene.calm } }
    Name {
        id: words
        x: 96
        anchors { bottom: parent.bottom; bottomMargin: scene.foot }
        width: 1300
        game: scene.shown
        opacity: !["library", "settings"].includes(scene.place) && scene.game && scene.same(scene.shown, scene.game) ? 1 : 0
        Behavior on opacity { enabled: words.opacity < 1; NumberAnimation { duration: scene.calm ? 0 : 200 } }
    }
}
