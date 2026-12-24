// What a person calls the place where the sound goes. The PC calls it "Navi 48 HDMI/DP Audio Controller Digital Stereo (HDMI 3)".
pragma Singleton
import QtQuick

QtObject {
    function short(device: var, output: bool): string {
        const raw = device?.description ?? "", hdmi = /\((HDMI|DisplayPort)( \d+)?\)\s*$/.exec(raw);
        if (hdmi) { return qsTr("TV or monitor") }
        const card = raw.replace(/\s+(Digital|Analog) (Stereo|Mono|Surround [\d.]+)( \(IEC958\))?\s*$/, "").trim();
        if (/(Audio Controller|High Definition Audio)$/i.test(card)) { return !output ? qsTr("Microphone socket") : /IEC958/.test(raw) ? qsTr("Digital output") : qsTr("Speakers or headphones") }
        return card || raw;
    }
    // Two that would have the same name get what tells them apart: the number of the socket, else all of what the PC says
    function of(device: var, all: var, output: bool): string {
        const mine = short(device, output), same = all.filter(d => d !== device && short(d, output) === mine);
        if (!same.length) { return mine }
        const socket = d => /\(((HDMI|DisplayPort)( \d+)?)\)\s*$/.exec(d.description)?.[1] ?? "", at = socket(device);
        return at && !same.some(d => socket(d) === at) ? mine + " (" + at + ")" : device.description;
    }
}
