// What the pages of a PC with several screens have in common. All of them are in one program.
pragma Singleton
import QtQuick

QtObject {
    property string secret: ""           // what has been typed so far
    property bool held: false            // somebody is choosing with the keyboard: nothing happens by itself any more
}
