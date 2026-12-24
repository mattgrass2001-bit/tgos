// Which windows are open, from the list KDE has for task bars. That is how the console knows that a game has opened and closed: no game is looked into, and no title is read.
import QtQuick
import org.kde.taskmanager

Item {
    id: windows
    property string me                   // the console's own name among them
    property var before: []              // the windows that were there before the start
    property var tool: null              // or a store was opened instead: the names of its windows
    property bool playing: false         // a window of the game is open
    readonly property bool there: { all.count; return look(w => w.AppId === me).length > 0 }
    // The launchers' own windows, and the small questions that scripts of theirs ask
    readonly property var launchers: ["steam", "steamwebhelper", "heroic", "com.heroicgameslauncher.hgl", "lutris", "net.lutris.lutris", "com.epicgames.launcher", "epicgameslauncher", "epicgameslauncher.exe", "zenity", "yad"]

    function look(test): var { const found = []; for (let i = 0; i < list.count; i++) { const w = list.itemAt(i)?.model; if (w?.IsWindow && test(w)) { found.push(i) } } return found }
    function game(w): bool { return tool ? tool.includes(w.AppId.toLowerCase()) : w.AppId !== me && !launchers.includes(w.AppId.toLowerCase()) && !before.includes(String(w.WinIdList)) }
    function expect(names: var): void { gone.interval = 6000; tool = names; before = look(w => true).map(i => String(list.itemAt(i).model.WinIdList)); playing = false; counted = 0; Qt.callLater(count) }
    property int counted: 0
    signal opened()                      // one more window of the game
    function count(): void { const n = look(game).length; if (n) { gone.stop(); playing = true; if (n > counted) { opened() } } else if (playing) { gone.start() } counted = n }
    function front(mine: bool): void { for (const i of look(mine ? w => w.AppId === me : game)) { all.requestActivate(all.makeModelIndex(i)) } }
    function quit(): void { gone.interval = 1500; for (const i of look(game)) { all.requestClose(all.makeModelIndex(i)) } }

    Timer { id: gone; interval: 6000; onTriggered: windows.playing = false }     // a game's first window often closes before its next one opens
    TasksModel { id: all; groupMode: TasksModel.GroupDisabled; sortMode: TasksModel.SortDisabled; filterByScreen: false; filterByVirtualDesktop: false; filterByActivity: false }
    Repeater {
        id: list
        model: all
        Item {
            required property var model
            readonly property string named: model.AppId
            onNamedChanged: Qt.callLater(windows.count)
        }
        onItemAdded: Qt.callLater(windows.count)
        onItemRemoved: Qt.callLater(windows.count)
    }
}
