// A PC that is made up: what the stand-ins for KDE's parts show, and what the screens of console mode did with them. lab/console/screens.qml fills it and looks at it.
pragma Singleton
import QtQuick

QtObject {
    id: pc
    property var windows: null           // the list of windows (TasksModel.qml)
    property var notices: null           // the notices that wait (WatchedNotificationsModel.qml)
    property var networks: null          // the Wi-Fi networks and cables (NetworkModel.qml)
    property var radio: null             // what joins them (Handler.qml)
    property var devices: []             // what is known over Bluetooth (Manager.qml)
    property var sounds: []              // where sound can come out (PulseObjectFilterModel.qml)
    property var watchers: []            // who listens on the session bus (SignalWatcher.qml)
    property bool service: false         // console mode's service is on the bus
    property bool plasma: true           // the desktop is there, which hands out the notices
    property bool serves: false          // console mode does that in its place
    property bool ending: false          // the PC turns off, or somebody signs out
    property string listening: ""        // how much of the controller it was asked to tell
    property var sensors: ({})           // what KDE's sensors say (Sensor.qml), by their names
    property var x11: []                 // the windows that are X11 ones, by their ids
    property bool deaf: false            // programs do not close when they are asked to
    property int longest: 200            // the shortest time of KDE's animations; 1: none
    property var answers: ({})           // what the service is asked → what it says, or a function of what came with the question
    property var held: null              // a list: answers wait in it until the case gives them
    property var did: []                 // everything that was asked of the PC, in turn: [what, ...]
    signal raised(string name)           // the list of windows was asked to put this one in front

    function reset(): void { service = deaf = ending = false; plasma = true; listening = ""; longest = 1; answers = {}; held = null; did = []; watchers = []; devices = []; sounds = []; x11 = []; sensors = {} }
    function note(...what): void { did.push(what) }
    function of(what: string): var { return did.filter(d => d[0] === what).map(d => d.slice(1)) }
    function tell(face: string, name: string, ...values): void { for (const w of watchers.filter(w => w.iface === face && typeof w["dbus" + name] === "function")) { w["dbus" + name](...values) } }
    function call(to: var): var {
        const values = to.arguments ?? [], what = to.member === "Ask" ? values[0] : to.member;
        if (to.member === "Listen") { service = true; listening = values[0]; note("Listen", values[0]); return {} }
        if (to.member === "getWindowInfo") { return { clientMachine: x11.includes(values[0]) ? "this-pc" : "" } }       // KWin
        if (to.member === "isShuttingDown") { return ending }
        if (to.member !== "Ask") { note(what, ...values); return {} }
        const value = JSON.parse(values[1]), answer = answers[what];
        note("ask", what, value);
        return typeof answer === "function" ? answer(value) : answer ?? {};
    }
}
