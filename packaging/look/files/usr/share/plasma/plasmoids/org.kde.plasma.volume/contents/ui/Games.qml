// Which screens a window in use covers whole. The bar, the notices and the start menu let nothing turn there: see Standing.covered().
import QtQuick
import QtQml.Models
import org.kde.taskmanager as TaskManager
import org.tgos.look

Instantiator {
    id: games
    model: TaskManager.TasksModel { groupMode: TaskManager.TasksModel.GroupDisabled; sortMode: TaskManager.TasksModel.SortDisabled }
    delegate: QtObject {
        required property var model
        readonly property bool covers: (model.IsWindow && model.IsActive && model.IsFullScreen) ?? false
        readonly property rect at: model.ScreenGeometry ?? Qt.rect(0, 0, 0, 0)
        onCoversChanged: Qt.callLater(games.look)
        onAtChanged: if (covers) { Qt.callLater(games.look) }
    }
    onObjectRemoved: Qt.callLater(look)

    function look(): void {
        const found = [];
        for (let i = 0; i < count; i++) {
            const window = objectAt(i);
            if (window?.covers) {
                found.push(window.at);
            }
        }
        Standing.games = found;
    }
}
