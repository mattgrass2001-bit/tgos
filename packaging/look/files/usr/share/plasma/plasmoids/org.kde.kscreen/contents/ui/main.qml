// The sign for the screens in the tray: how two of them are used, and presentation mode, which keeps the screen on. KDE's program behind this item sets the screens up.
// The folder has the name of KDE's item and stands before it: a version without the look has KDE's again.
import QtQuick
import org.kde.config as Config
import org.kde.kcmutils as Settings
import org.kde.plasma.core as PlasmaCore
import org.kde.plasma.plasma5support as Support
import org.kde.plasma.plasmoid

PlasmoidItem {
    id: root

    property bool presenting: false
    property bool asked: false           // the answer is still to come
    // programs that keep the screen on by themselves
    readonly property var others: Object.entries(power.data.Inhibitions ?? {}).filter(one => one[0] !== "plasmashell" && one[0] !== "plasmoidviewer").map(one => one[1])

    function present(on: bool): void {
        if (asked) { return }
        const service = power.serviceForSource("PowerDevil"), order = service.operationDescription((on ? "begin" : "stop") + "SuppressingScreenPowerManagement");
        if (on) { order.reason = i18nd("plasma_applet_org.kde.kscreen", "User enabled presentation mode") }
        asked = true;
        service.startOperationCall(order).finished.connect(job => {
            asked = false;
            if (job.result === true) { presenting = on }
        });
    }

    Support.DataSource {
        id: power
        engine: "powermanagement"
        connectedSources: ["PowerDevil", "Inhibitions"]
        // the power service can come later, or once more
        onSourceAdded: source => { disconnectSource(source); connectSource(source) }
        onSourceRemoved: source => disconnectSource(source)
    }

    Plasmoid.status: presenting ? PlasmaCore.Types.ActiveStatus : PlasmaCore.Types.PassiveStatus
    Plasmoid.icon: "preferences-desktop-display-randr-symbolic"
    toolTipSubText: presenting ? i18nd("plasma_applet_org.kde.kscreen", "Presentation mode is enabled") : ""
    toolTipTextFormat: Text.PlainText

    fullRepresentation: Screens { owner: root }

    PlasmaCore.Action {
        id: configure
        text: i18nd("plasma_applet_org.kde.kscreen", "Configure Display Settings…")
        icon.name: "configure"
        visible: Config.KAuthorized.authorizeControlModule("kcm_kscreen")
        onTriggered: Settings.KCMLauncher.openSystemSettings("kcm_kscreen")
    }
    Component.onCompleted: Plasmoid.setInternalAction("configure", configure)
}
