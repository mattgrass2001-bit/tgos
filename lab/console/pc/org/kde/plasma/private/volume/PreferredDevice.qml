pragma Singleton
import QtQuick

QtObject {
    property QtObject sink: QtObject { property string name: "speakers"; property string description: "Speakers"; property int volume: 32768; property bool muted: false }
    property QtObject source: null
}
