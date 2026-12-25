// What the pages of a PC with several screens have in common. All of them are in one program.
pragma Singleton
import QtQuick

QtObject {
    property string secret: ""           // what has been typed so far
    // where the lock's password check stands. There is one check for all screens, so a screen that comes while it runs knows it, too
    property bool asked: false           // it waits for an answer
    property bool sent: false            // it has its answer and has not decided yet
    property bool early: false           // it has just refused a password, and the next one waits a moment (Lock.qml, answer)
    property bool more: false            // it asked for something besides the password, for example a code
    property bool held: false            // somebody is choosing with the keyboard: nothing happens by itself any more
}
