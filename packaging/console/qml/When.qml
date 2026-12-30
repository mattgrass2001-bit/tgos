// Dates, times and sizes in the words the screens use.
pragma Singleton
import QtQuick

QtObject {
    function last(seconds: real): string {
        const day = new Date(seconds * 1000), days = Math.round((new Date().setHours(0, 0, 0, 0) - new Date(day).setHours(0, 0, 0, 0)) / 864e5);
        return !seconds ? qsTr("Not yet") : days <= 0 ? qsTr("Today") : days === 1 ? qsTr("Yesterday")
            : days < 7 ? day.toLocaleDateString(Qt.locale(), "dddd") : day.toLocaleDateString(Qt.locale(), date(day.getFullYear() !== new Date().getFullYear()));
    }
    // "December 11", and the year when it's another one: the long form of the language, without the day of the week
    function date(year: bool): string { const long = Qt.locale().dateFormat(Locale.LongFormat).replace(/[\s,]*dddd[\s,]*/, ""); return year ? long : long.replace(/[\s,/]*y+[\s,/]*/, "") }
    function played(seconds: real): string {
        const word = last(seconds);
        return !seconds ? qsTr("Not played yet") : qsTr("Played %1").arg(word === qsTr("Today") || word === qsTr("Yesterday") ? word.toLowerCase() : word);
    }
    function long(minutes: int): string {
        const hours = Math.round(minutes / 60);
        return minutes < 1 ? "" : minutes === 1 ? qsTr("1 minute") : hours < 1 ? qsTr("%1 minutes").arg(minutes) : hours === 1 ? qsTr("1 hour") : qsTr("%1 hours").arg(hours);
    }
    function playing(minutes: real): string { return minutes < 1 ? qsTr("Just started") : minutes < 60 ? qsTr("Playing for %1 min").arg(Math.floor(minutes)) : qsTr("Playing for %1 h %2 min").arg(Math.floor(minutes / 60)).arg(Math.floor(minutes % 60)) }
    function size(bytes: real): string { return bytes <= 0 ? "" : bytes < 95e7 ? qsTr("%1 MB").arg(Math.max(1, Math.round(bytes / 1e6))) : qsTr("%1 GB").arg(bytes < 995e7 ? (bytes / 1e9).toFixed(1) : Math.round(bytes / 1e9)) }
}
