// The status of the PC as one button in the bar, and one panel for it. What the PC reports and does comes from KDE's own modules (NetworkManager, PulseAudio,
// BlueZ, PowerDevil, notifications); the button, the panel and how they answer are here. The folder has the name of KDE's volume item and stands in its place,
// and the tray's other items for the same things are not in the image (see install.sh): a version without the look then has all of them again by itself, and
// a volume control where this one was. The system tray offers it too, for a bar that somebody arranged without it; there it is one sign, and it hides while a
// bar has the button.
import QtQuick
import QtQuick.Layouts
import org.kde.bluezqt as BluezQt
import org.kde.kcmutils as Settings
import org.kde.kirigami as Kirigami
import org.kde.notificationmanager as Notifications
import org.kde.plasma.core as PlasmaCore
import org.kde.plasma.networkmanagement as Network
import org.kde.plasma.plasma5support as Plasma5Support
import org.kde.plasma.plasmoid
import org.kde.plasma.private.battery as Battery
import org.kde.plasma.private.batterymonitor as Power
import org.kde.plasma.private.brightnesscontrolplugin as Brightness
import org.kde.plasma.private.volume as Sound
import org.kde.plasma.workspace.dbus as DBus
import org.tgos.look
import "words.js" as Words

PlasmoidItem {
    id: root

    readonly property var words: Words.of(Qt.locale().name, (domain, context, text) => context ? i18ndc(domain, context, text) : i18nd(domain, text))
    readonly property alias net: net
    readonly property alias sound: sound
    readonly property alias screens: screens
    readonly property alias keys: keys
    readonly property alias battery: battery
    readonly property alias modes: modes
    readonly property alias awake: awake
    readonly property alias quiet: quiet
    readonly property alias shade: shade

    // what the bar leaves; asked here, because the panel is on no screen yet when it is made
    readonly property int bar: Plasmoid.formFactor === PlasmaCore.Types.Horizontal && compactRepresentationItem ? compactRepresentationItem.height : 0
    readonly property int room: Screen.height > 0 ? Screen.height - Math.max(90, bar + 50) : 600

    toolTipMainText: net.about
    toolTipSubText: [sound.about, battery.hasInternalBatteries ? battery.about : "", awake.isManuallyInhibited ? words.stayAwake : ""].filter(t => t).join("\n")
    preferredRepresentation: inTray ? null : Plasmoid.formFactor === PlasmaCore.Types.Planar ? fullRepresentation : compactRepresentation          // the tray shows only what has none
    property bool typing: false          // a password: another window that comes up must not throw it away
    hideOnWindowDeactivate: !typing
    Plasmoid.icon: sound.icon
    Plasmoid.status: inTray && Standing.bars > 0 ? PlasmaCore.Types.HiddenStatus : PlasmaCore.Types.ActiveStatus

    readonly property bool inTray: (Plasmoid.containmentDisplayHints & PlasmaCore.Types.ContainmentDrawsPlasmoidHeading) !== 0
    readonly property bool inBar: !inTray && (Plasmoid.formFactor === PlasmaCore.Types.Horizontal || Plasmoid.formFactor === PlasmaCore.Types.Vertical)
    property bool counted: false
    function count(there: bool): void {
        if (there !== counted) {
            counted = there;
            Standing.bars += there ? 1 : -1;
        }
    }
    property bool shown: false
    function show(open: bool): void {
        if (open !== shown) {
            shown = open;
            Standing.open += open ? 1 : -1;
        }
    }
    onInBarChanged: count(inBar)
    // on the desktop the panel always stands open, and Plasma calls that expanded too
    readonly property bool opened: expanded && (inBar || inTray)
    onOpenedChanged: show(opened)
    Component.onDestruction: { count(false); show(false) }

    Games {}

    // ---- the network ----------------------------------------------------------------------------------------------------------------------------

    QtObject {
        id: net
        readonly property Network.NetworkStatus status: Network.NetworkStatus {}
        readonly property Network.ConnectionIcon sign: Network.ConnectionIcon { connectivity: net.status.connectivity }
        readonly property Network.EnabledConnections enabled: Network.EnabledConnections {}
        readonly property Network.AvailableDevices devices: Network.AvailableDevices {}
        readonly property Network.WirelessStatus wireless: Network.WirelessStatus {}
        readonly property Network.Handler handler: Network.Handler {}

        readonly property string icon: sign.connectionIcon
        readonly property bool wired: icon.startsWith("network-wired") && icon.indexOf("disconnected") < 0
        // through a phone or a modem: KDE says which way it is by the picture alone
        readonly property bool elsewhere: icon.startsWith("network-mobile") || icon.startsWith("network-wireless-bluetooth")
        readonly property bool hasWifi: devices.wirelessDeviceAvailable
        readonly property bool wifiOn: enabled.wirelessEnabled && enabled.wirelessHwEnabled && !Network.Configuration.airplaneModeEnabled
        readonly property bool wifi: hasWifi && !wired && !elsewhere
        readonly property string name: wifi ? i18nd("plasmanetworkmanagement-libs", "Wi-Fi") : i18nd("plasma_applet_org.kde.plasma.bluetooth", "Network")
        readonly property string connected: i18ndc("plasmanetworkmanagement-libs", "A network device is connected, with global network connectivity", "Connected")
        readonly property string notConnected: i18ndc("plasmanetworkmanagement-libs", "description of unconnected network interface state", "Not connected")
        readonly property DBus.DBusServiceWatcher service: DBus.DBusServiceWatcher { busType: DBus.BusType.System; watchedService: "org.freedesktop.NetworkManager" }
        readonly property bool there: service.registered
        readonly property bool airplane: Network.Configuration.airplaneModeEnabled
        readonly property bool joined: there && (wired || elsewhere || wireless.wifiSSID !== "")
        readonly property string value: cutOff ? root.words.noInternet : !joined ? (there && hasWifi && !wifiOn ? root.words.off : notConnected) : wired || elsewhere ? connected : wireless.wifiSSID
        // what the page and the tooltip say when there is more to say
        readonly property string trouble: !there ? Say.it(i18ndc("plasmanetworkmanagement-libs", "@info:status", "NetworkManager service is not running")) : airplane ? i18nd("plasma_applet_org.kde.plasma.networkmanagement", "Airplane mode is enabled") : cutOff ? root.words.noInternet : ""
        readonly property string about: name + ": " + (joined && wifi ? [wireless.wifiSSID, trouble].filter(t => t).join(" · ") : trouble || value)
        readonly property bool needsSignIn: there && status.connectivity === 2           // NetworkManager's "portal": a hotel's or a café's page wants an answer first

        // connected, and still no way out: "none" or "limited". NetworkManager says so for a moment after every new connection too
        readonly property bool dry: joined && !sign.connecting && (status.connectivity === 1 || status.connectivity === 3)
        property bool cutOff: false
        // KDE marks its sign for a login page and for "limited", not for "none"
        readonly property string picture: !there ? "network-wired-disconnected" : cutOff && /^network-(wireless-\d+|wired-activated)$/.test(icon) ? icon + "-limited" : icon
        onDryChanged: if (!dry) { cutOff = false }
        readonly property Timer sure: Timer { interval: 3000; running: net.dry; onTriggered: net.cutOff = true }

        function setWifi(on: bool): void {
            if (on && Network.Configuration.airplaneModeEnabled) {
                handler.enableAirplaneMode(false);
                Network.Configuration.airplaneModeEnabled = false;
            }
            handler.enableWireless(on);
        }
    }

    // ---- sound ----------------------------------------------------------------------------------------------------------------------------------

    Sound.GlobalConfig { id: soundSettings }
    Sound.VolumeFeedback { id: feedback }

    QtObject {
        id: sound
        readonly property var sink: Sound.PreferredDevice.sink && Sound.PreferredDevice.sink.name !== "auto_null" ? Sound.PreferredDevice.sink : null
        readonly property bool muted: sink?.muted ?? true
        readonly property int volume: sink ? percent(sink.volume) : 0
        readonly property int most: soundSettings.raiseMaximumVolume || volume > 101 ? 150 : 100
        readonly property string icon: Sound.AudioIcon.forVolume(volume, muted, "")
        readonly property string about: !sink ? "" : (muted ? i18nd("plasma_applet_org.kde.plasma.volume", "Audio Muted") : i18nd("plasma_applet_org.kde.plasma.volume", "Volume at %1%", volume)) + (sink.description ? " · " + sink.description : "")

        function percent(volume: real): int { return Math.round(volume / Sound.PulseAudio.NormalVolume * 100) }
        function set(device: var, percent: real): void {
            if (device) {
                device.volume = Math.round(Sound.PulseAudio.NormalVolume * percent / 100);
                device.muted = percent < 1;
            }
        }
        function play(device: var): void {
            if (soundSettings.audioFeedback && device) {
                feedback.play(device.index);
            }
        }
    }

    // ---- brightness, and light or dark --------------------------------------------------------------------------------------------------------

    Brightness.KeyboardBrightnessControl { id: keys; isSilent: root.opened }
    Brightness.ScreenBrightnessControl {
        id: screens
        isSilent: root.opened
        function set(screen: string, most: int, percent: real): void {
            // the lowest step is dark on some screens, and a dark screen cannot be turned up again with the mouse
            setBrightness(screen, Math.max(Math.ceil(most / 100), Math.round(most * percent / 100)));
        }
    }

    // What the switch shows is what is seen: a look that somebody chose in the settings is dark or light too. Changing takes a second or two; until then the switch
    // shows what was asked for, and goes back when nothing came of it
    SystemPalette { id: palette }
    QtObject {
        id: shade
        readonly property bool dark: palette.window.hslLightness < 0.5
        property bool wanted: false
        readonly property bool turning: patience.running
        readonly property bool shown: turning ? wanted : dark
        property string doing: ""
        readonly property Timer patience: Timer { interval: 8000 }
        onDarkChanged: if (dark === wanted) { patience.stop() }
        function turn(): void {
            wanted = !shown;
            patience.restart();
            next();
        }
        // one after the other: two changes at once would leave half of each
        function next(): void {
            if (doing === "" && turning && wanted !== dark) {
                doing = "/usr/libexec/tgos/dark-mode " + (wanted ? "on Light" : "off Dark");
                changer.connectSource(doing);
            }
        }
        function done(): void { doing = ""; next() }
    }
    Plasma5Support.DataSource {
        id: changer
        engine: "executable"
        onNewData: source => { disconnectSource(source); colored.restart() }
    }
    Timer { id: colored; interval: 500; onTriggered: shade.done() }         // the new colors arrive a little after the program has ended

    // ---- power and quiet ------------------------------------------------------------------------------------------------------------------------

    Battery.BatteryControlModel {
        id: battery
        readonly property string icon: "battery-" + String(Math.round(percent / 10) * 10).padStart(3, "0") + (pluggedIn ? "-charging" : "")
        readonly property string about: i18nd("plasma_engine_soliddevice", "Battery") + ": " + percent + "%"
    }
    Power.PowerProfilesControl { id: modes; isSilent: root.opened }
    Power.InhibitionControl { id: awake; isSilent: root.opened }

    Notifications.Settings {
        id: quiet
        property double now: Date.now()
        // also while a program holds the notices back, as the bell in the clock shows it
        readonly property bool on: { const until = notificationsInhibitedUntil.getTime(); return Notifications.Server.inhibited || !isNaN(until) && until > now }
        readonly property string who: notificationInhibitionApplications.map((name, i) => {
            const why = notificationInhibitionReasons[i] ?? "", kdes = "plasma_applet_org.kde.plasma.notifications";
            return why ? i18ndc(kdes, "Do not disturb until app has finished (reason)", "While %1 is active (%2)", name, why) : i18ndc(kdes, "Do not disturb until app has finished", "While %1 is active", name);
        }).join(" · ")
        readonly property Timer clock: Timer { interval: 20000; repeat: true; triggeredOnStart: true; running: !isNaN(quiet.notificationsInhibitedUntil.getTime()); onTriggered: quiet.now = Date.now() }
        function set(on: bool): void {
            now = Date.now();
            if (on) {
                const until = new Date();
                until.setFullYear(until.getFullYear() + 1);         // as KDE's own switch does it: until it is turned off
                notificationsInhibitedUntil = until;
            } else {
                notificationsInhibitedUntil = undefined;
                revokeApplicationInhibitions();
                Notifications.Server.inhibited = false;             // or what else holds them back, such as mirrored screens, would leave the switch on
            }
            save();
        }
    }

    // ---- the button in the bar ------------------------------------------------------------------------------------------------------------------

    compactRepresentation: MouseArea {
        id: button

        property bool wasExpanded: false
        property int turned: 0
        readonly property bool upright: Plasmoid.formFactor === PlasmaCore.Types.Vertical
        readonly property int thick: upright ? width : height
        readonly property int size: thick >= 40 ? 22 : 16
        readonly property int length: (upright ? signs.implicitHeight : signs.implicitWidth) + 20

        Layout.minimumWidth: upright ? 0 : length
        Layout.preferredWidth: upright ? -1 : length
        Layout.maximumWidth: upright ? Infinity : length
        Layout.minimumHeight: upright ? length : 0
        Layout.preferredHeight: upright ? length : -1
        Layout.maximumHeight: upright ? length : Infinity
        hoverEnabled: true
        acceptedButtons: Qt.LeftButton | Qt.MiddleButton
        Accessible.role: Accessible.Button
        Accessible.name: Plasmoid.title
        Accessible.description: root.toolTipMainText + ". " + root.toolTipSubText
        Accessible.onPressAction: root.expanded = !root.expanded

        onPressed: wasExpanded = root.expanded
        onClicked: mouse => { if (mouse.button === Qt.MiddleButton) { Sound.GlobalService.globalMuteSinks() } else { root.expanded = !wasExpanded } }
        onWheel: wheel => {
            turned += (wheel.inverted ? -1 : 1) * (wheel.angleDelta.y || -wheel.angleDelta.x);
            for (; turned >= 120; turned -= 120) { Sound.GlobalService.volumeUp() }
            for (; turned <= -120; turned += 120) { Sound.GlobalService.volumeDown() }
        }

        // in the tray there is room for one sign: the one that says something is wrong, or else the sound
        readonly property string only: !root.inTray ? "" : battery.hasInternalBatteries && battery.percent <= 20 && !battery.pluggedIn ? "battery" : net.sign.connecting || net.needsSignIn || net.cutOff || net.value === net.notConnected ? "net" : "sound"

        Press {
            anchors.centerIn: parent
            visible: !root.inTray
            width: button.upright ? button.thick : parent.width - 2
            height: button.upright ? parent.height - 2 : button.thick
            radius: 12
            hovered: button.containsMouse
            pressed: button.pressed
        }

        GridLayout {
            id: signs
            anchors.centerIn: parent
            flow: button.upright ? GridLayout.TopToBottom : GridLayout.LeftToRight
            rows: button.upright ? -1 : 1
            columns: button.upright ? 1 : -1
            rowSpacing: 10
            columnSpacing: 10
            scale: button.pressed ? 0.92 : 1
            Behavior on scale { NumberAnimation { duration: button.pressed ? Kirigami.Units.shortDuration / 2 : Kirigami.Units.longDuration; easing.type: Easing.OutCubic } }

            component Sign: Kirigami.Icon { implicitWidth: button.size; implicitHeight: button.size }
            // Do Not Disturb has its sign in the tray, where the notices are
            Sign { source: "system-suspend-inhibited"; visible: awake.isManuallyInhibited && !root.inTray }
            Item {
                visible: button.only === "" || button.only === "net"
                implicitWidth: button.size
                implicitHeight: button.size
                Sign { anchors.fill: parent; source: net.picture + "-symbolic"; visible: !net.sign.connecting }
                Busy { anchors.centerIn: parent; visible: net.sign.connecting }
            }
            Sign { source: sound.icon + (sound.icon.endsWith("-symbolic") ? "" : "-symbolic"); visible: button.only === "" || button.only === "sound" }
            Sign { source: battery.icon + "-symbolic"; visible: battery.hasInternalBatteries && (button.only === "" || button.only === "battery") }
        }
    }

    fullRepresentation: Panel { status: root }

    // ---- the menu of a right click --------------------------------------------------------------------------------------------------------------

    component Way: PlasmaCore.Action {
        required property string module
        onTriggered: Settings.KCMLauncher.openSystemSettings(module)
    }
    Plasmoid.contextualActions: [
        Way { module: "kcm_networkmanagement"; icon.name: "network-wired-symbolic"; text: i18nd("plasma_applet_org.kde.plasma.networkmanagement", "&Configure Network Connections…") },
        Way { module: "kcm_bluetooth"; icon.name: "network-bluetooth-symbolic"; visible: BluezQt.Manager.adapters.length > 0; text: Say.it(i18ndc("plasma_applet_org.kde.plasma.bluetooth", "@action:inmenu", "Configure &Bluetooth…")) },
        Way { module: "kcm_pulseaudio"; icon.name: "audio-volume-high-symbolic"; text: i18nd("plasma_applet_org.kde.plasma.volume", "&Configure Audio Devices…") },
        Way { module: "kcm_powerdevilprofilesconfig"; icon.name: "battery-profile-performance-symbolic"; text: i18nd("plasma_applet_org.kde.plasma.battery", "&Configure Power Management…") }
    ]

    // the mark in the tray that shows which program is listening through the microphone
    Component.onCompleted: {
        Sound.MicrophoneIndicator.init();
        Plasmoid.removeInternalAction("configure");          // a window with a shortcut and nothing else
        count(inBar);
    }
}
