// The status of the PC as one button in the bar, and one panel for it. What the PC reports and does comes from KDE's own modules (NetworkManager, PulseAudio,
// BlueZ, PowerDevil, notifications); the button, the panel and how they answer are here. The folder has the name of KDE's volume item and stands in its place,
// and the tray's other items for the same things are not in the image (see install.sh): a version without the look then has all of them again by itself, and
// a volume control where this one was. The system tray offers it too, for a bar that somebody arranged without it; there it is one sign, and it hides while a
// bar has the button.
import QtQuick
import QtQuick.Layouts
import org.kde.bluezqt as BluezQt
import org.kde.kirigami as Kirigami
import org.kde.notificationmanager as Notifications
import org.kde.plasma.core as PlasmaCore
import org.kde.plasma.networkmanagement as Network
import org.kde.plasma.plasmoid
import org.kde.plasma.private.battery as Battery
import org.kde.plasma.private.brightnesscontrolplugin as Brightness
import org.kde.plasma.private.volume as Sound
import org.tgos.look
import "words.js" as Words

PlasmoidItem {
    id: root

    readonly property var words: Words.of(Qt.locale().name)
    readonly property alias net: net
    readonly property alias sound: sound
    readonly property alias light: light
    readonly property alias keys: keys
    readonly property alias battery: battery
    readonly property alias quiet: quiet

    readonly property int room: Screen.height > 0 ? Screen.height - 90 : 600        // what the bar leaves; asked here, because the panel is on no screen yet when it is made

    toolTipMainText: net.about
    toolTipSubText: [sound.about, battery.hasBatteries ? battery.about : ""].filter(t => t).join("\n")
    preferredRepresentation: inTray ? null : Plasmoid.formFactor === PlasmaCore.Types.Planar ? fullRepresentation : compactRepresentation          // the tray shows only what has none
    hideOnWindowDeactivate: true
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
        readonly property string value: wired || elsewhere ? connected : hasWifi && !wifiOn ? root.words.off : wireless.wifiSSID !== "" ? wireless.wifiSSID : notConnected
        readonly property string about: name + ": " + value
        readonly property bool needsSignIn: status.connectivity === 2           // NetworkManager's "portal": a hotel's or a café's page wants an answer first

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
        readonly property string about: !sink ? "" : muted ? i18nd("plasma_applet_org.kde.plasma.volume", "Audio Muted") : i18nd("plasma_applet_org.kde.plasma.volume", "Volume at %1%", volume)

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

    // ---- brightness: one slider for every screen ------------------------------------------------------------------------------------------------

    Brightness.KeyboardBrightnessControl { id: keys; isSilent: root.opened }
    Brightness.ScreenBrightnessControl { id: screens; isSilent: root.opened }

    QtObject {
        id: light
        readonly property bool available: screens.isBrightnessAvailable && list.count > 0
        property real percent: 100
        readonly property Instantiator list: Instantiator {
            model: screens.displays
            delegate: QtObject {
                required property string displayName
                required property int brightness
                required property int maxBrightness
                required property int index
                readonly property real percent: maxBrightness > 0 ? 100 * brightness / maxBrightness : 100
                onPercentChanged: if (index === 0) { light.percent = percent }
                Component.onCompleted: if (index === 0) { light.percent = percent }
            }
        }

        function set(percent: real): void {
            for (let i = 0; i < list.count; ++i) {
                const screen = list.objectAt(i);
                // the lowest step is dark on some screens, and a dark screen cannot be turned up again with the mouse
                screens.setBrightness(screen.displayName, Math.max(Math.ceil(screen.maxBrightness / 100), Math.round(screen.maxBrightness * percent / 100)));
            }
        }
    }

    // ---- power and quiet ------------------------------------------------------------------------------------------------------------------------

    Battery.BatteryControlModel {
        id: battery
        readonly property string icon: "battery-" + String(Math.round(percent / 10) * 10).padStart(3, "0") + (pluggedIn ? "-charging" : "")
        readonly property string about: i18nd("plasma_engine_soliddevice", "Battery") + ": " + percent + "%"
    }

    Notifications.Settings {
        id: quiet
        property double now: Date.now()
        readonly property bool on: { const until = notificationsInhibitedUntil.getTime(); return !isNaN(until) && until > now }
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
        readonly property string only: !root.inTray ? "" : battery.hasBatteries && battery.percent <= 20 && !battery.pluggedIn ? "battery" : net.sign.connecting || net.needsSignIn || net.value === net.notConnected ? "net" : "sound"

        Press {
            anchors.centerIn: parent
            visible: !root.inTray
            width: button.upright ? button.thick - 8 : parent.width - 2
            height: button.upright ? parent.height - 2 : button.thick - 8
            radius: 9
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
            Behavior on scale { NumberAnimation { duration: button.pressed ? Kirigami.Units.shortDuration / 2 : Kirigami.Units.longDuration; easing.type: button.pressed ? Easing.OutQuad : Easing.OutBack } }

            component Sign: Kirigami.Icon { implicitWidth: button.size; implicitHeight: button.size }
            Sign { source: "notifications-disabled-symbolic"; visible: quiet.on && !root.inTray }
            Item {
                visible: button.only === "" || button.only === "net"
                implicitWidth: button.size
                implicitHeight: button.size
                Sign { anchors.fill: parent; source: net.icon + "-symbolic"; visible: !net.sign.connecting }
                Busy { anchors.centerIn: parent; visible: net.sign.connecting }
            }
            Sign { source: sound.icon + (sound.icon.endsWith("-symbolic") ? "" : "-symbolic"); visible: button.only === "" || button.only === "sound" }
            Sign { source: battery.icon + "-symbolic"; visible: battery.hasBatteries && (button.only === "" || button.only === "battery") }
        }
    }

    fullRepresentation: Panel { status: root }

    // the mark in the tray that shows which program is listening through the microphone
    Component.onCompleted: {
        Sound.MicrophoneIndicator.init();
        count(inBar);
    }
}
