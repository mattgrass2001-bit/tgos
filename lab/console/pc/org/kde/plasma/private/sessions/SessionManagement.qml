import QtQuick
import tgos.pc

QtObject {
    enum ConfirmationMode { Default, Skip, ForcePrompt }
    function requestShutdown(how: int): void { Pc.note("off", how === SessionManagement.Skip ? "at once" : "KDE asks") }
    function requestReboot(how: int): void { Pc.note("restart", how === SessionManagement.Skip ? "at once" : "KDE asks") }
    function suspend(): void { Pc.note("sleep") }
}
