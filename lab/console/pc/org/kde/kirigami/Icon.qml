import QtQuick

Item { property var source; property string fallback; readonly property bool valid: !!source }
