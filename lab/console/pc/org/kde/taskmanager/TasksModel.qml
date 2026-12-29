import QtQuick
import tgos.pc

ListModel {
    id: all
    enum GroupMode { GroupDisabled, GroupApplications }
    enum SortMode { SortDisabled, SortManual }
    property int groupMode
    property int sortMode
    property bool filterByScreen
    property bool filterByVirtualDesktop
    property bool filterByActivity
    function at(name: string): int { for (let i = 0; i < count; i++) { if (get(i).AppId === name) { return i } } return -1 }
    property int layers: 0
    function front(name: string): void { for (let i = 0; i < count; i++) { setProperty(i, "IsActive", get(i).AppId === name); if (get(i).AppId === name) { setProperty(i, "StackingOrder", ++layers) } } }
    function active(): bool { for (let i = 0; i < count; i++) { if (get(i).IsActive) { return true } } return false }
    function makeModelIndex(row: int): int { return row }
    function requestActivate(row: int): void { const name = get(row).AppId; Pc.note("front", name); Pc.raised(name) }
    function requestClose(row: int): void { const name = get(row).AppId; Pc.note("close", name); if (!Pc.deaf) { Qt.callLater(() => { const i = at(name); if (i >= 0) { remove(i) } }) } }
    function requestToggleMinimized(row: int): void { const w = get(row); Pc.note("minimize", w.AppId); setProperty(row, "IsMinimized", !w.IsMinimized) }
    function requestToggleMaximized(row: int): void { const w = get(row); Pc.note("maximize", w.AppId); setProperty(row, "IsMaximized", !w.IsMaximized) }
    function requestToggleFullScreen(row: int): void { const w = get(row); Pc.note("full", w.AppId); setProperty(row, "IsFullScreen", !w.IsFullScreen) }
    Component.onCompleted: Pc.windows = all
}
