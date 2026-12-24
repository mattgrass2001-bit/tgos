// The battery, the power modes, and what keeps the PC awake.
import QtQuick
import QtQuick.Layouts
import org.kde.coreaddons as KCoreAddons
import org.kde.kirigami as Kirigami
import org.tgos.look

Subpage {
    id: page
    readonly property string domain: "plasma_applet_org.kde.plasma.battery"
    readonly property var battery: panel.status.battery
    readonly property var power: panel.status.modes
    readonly property var awake: panel.status.awake
    property string asked: ""
    // PowerDevil knows why a mode is not what was chosen. Each of these is one sentence of KDE's
    readonly property var reasons: {
        const texts = [], lap = "lap-detected", hot = "high-operating-temperature", active = power.activeProfile;
        if (power.inhibitionReason) {
            texts.push(power.inhibitionReason === lap ? i18nd(domain, "Performance mode has been disabled to reduce heat generation because the computer has detected that it may be sitting on your lap.")
                : power.inhibitionReason === hot ? i18nd(domain, "Performance mode is unavailable because the computer is running too hot.") : i18nd(domain, "Performance mode is unavailable."));
        }
        if (power.degradationReason && active === "performance") {
            texts.push(power.degradationReason === lap ? i18nd(domain, "Performance may be lowered to reduce heat generation because the computer has detected that it may be sitting on your lap.")
                : power.degradationReason === hot ? i18nd(domain, "Performance may be reduced because the computer is running too hot.") : i18nd(domain, "Performance may be reduced."));
        }
        for (const hold of Array.from(power.profileHolds ?? []).filter(hold => (hold.Profile ?? hold.profile) === active)) {
            texts.push(i18ndc(domain, "%1 is the name of the application, %2 is the reason provided by it for activating performance mode", "%1: %2", hold.Name ?? hold.name, hold.Reason ?? hold.reason));
        }
        return texts;
    }

    name: "power"
    title: panel.powerName
    module: "kcm_powerdevilprofilesconfig"
    scrolls: view

    Connections { target: page.power; function onActiveProfileChanged() { page.asked = "" } function onProfileErrorChanged() { page.asked = "" } }
    Timer { running: page.asked !== ""; interval: 6000; onTriggered: page.asked = "" }

    component Fact: Line { Layout.fillWidth: true; hoverEnabled: false; focusPolicy: Qt.NoFocus; down: false; Accessible.role: Accessible.StaticText }
    component Head: Text { Layout.fillWidth: true; Layout.margins: 10; Layout.bottomMargin: 4; textFormat: Text.PlainText; font: Kirigami.Theme.smallFont; color: Kirigami.Theme.disabledTextColor; horizontalAlignment: Text.AlignLeft }

    Flickable {
        id: view
        anchors.fill: parent
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        contentHeight: all.implicitHeight + 8
        interactive: contentHeight > height

        ColumnLayout {
            id: all
            width: view.width - (view.interactive ? 10 : 0)
            spacing: 2

            Fact {
                visible: page.battery.hasInternalBatteries
                iconName: page.battery.icon + "-symbolic"
                text: page.battery.percent + "%"
                value: page.battery.pluggedIn ? page.panel.words.pluggedIn : page.battery.smoothedRemainingMsec > 0 ? KCoreAddons.Format.formatDuration(page.battery.smoothedRemainingMsec, KCoreAddons.FormatTypes.HideSeconds) : ""
            }
            // a mouse, a headset, a controller
            Repeater {
                model: page.battery
                delegate: Fact {
                    required property var model
                    visible: !model.IsPowerSupply
                    iconName: ({ Mouse: "input-mouse", Keyboard: "input-keyboard", GamingInput: "input-gamepad", Headset: "audio-headset", Headphone: "audio-headphones", Phone: "smartphone" })[model.Type]
                        ?? "battery-" + String(Math.round(model.Percent / 10) * 10).padStart(3, "0") + "-symbolic"
                    text: model.PrettyName
                    ends: true
                    value: model.Percent + "%"
                }
            }

            Head { visible: page.battery.hasBatteries && modes.count > 0; text: page.panel.words.powerMode }
            Repeater {
                id: modes
                model: ["power-saver", "balanced", "performance"].filter(mode => Array.from(page.power.profiles).includes(mode))
                delegate: Line {
                    required property string modelData
                    Layout.fillWidth: true
                    iconName: "battery-profile-" + (modelData === "power-saver" ? "powersave" : modelData) + "-symbolic"
                    text: page.panel.modeName(modelData)
                    chooses: true
                    on: page.power.activeProfile === modelData
                    busy: page.asked === modelData
                    onClicked: if (!on) { page.asked = modelData; page.power.setProfile(modelData) }
                }
            }
            Repeater { model: page.reasons; delegate: Head { required property string modelData; Layout.leftMargin: 44; Layout.topMargin: 2; text: modelData; wrapMode: Text.Wrap } }

            Rectangle { Layout.fillWidth: true; Layout.margins: 6; visible: modes.count > 0 || page.battery.hasBatteries; implicitHeight: 1; color: Kirigami.Theme.textColor; opacity: 0.1 }
            Line {
                Layout.fillWidth: true
                iconName: "system-suspend-inhibited"
                text: page.panel.words.stayAwake
                // the law of the EU asks for this sentence
                about: on ? Say.it(i18ndc(page.domain, "@label corresponding to Manually Block Sleep and Screen Locking toggle", "This will result in higher energy consumption.")) : ""
                switches: true
                on: page.awake.isManuallyInhibited
                onClicked: on ? page.awake.uninhibit() : page.awake.inhibit(text)
            }
            // the programs that keep the PC awake by themselves; the switch takes that away from one, until it is given back
            Repeater {
                model: page.awake.requestedInhibitions
                delegate: Line {
                    required property var modelData
                    Layout.fillWidth: true
                    iconName: modelData.icon || "applications-other"
                    text: modelData.prettyName || modelData.appName
                    about: modelData.reason
                    switches: true
                    on: modelData.allowed
                    onClicked: page.awake.setInhibitionAllowed(modelData.appName, modelData.reason, !on)
                }
            }
        }
    }
    Bar { view: view }
}
