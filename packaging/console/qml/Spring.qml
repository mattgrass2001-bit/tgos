// A movement that can turn around at any moment without a jerk: a critically damped spring, exact at every refresh rate.
// (Qt's SpringAnimation counts in steps of 16 ms, so on a 120 Hz television it moves at half the rate.)
import QtQuick

FrameAnimation {
    id: spring
    property real target: 0
    property real value: 0
    property real response: Look.quick         // seconds; 90% of the way after two thirds of it
    property bool calm: false            // reduced motion: be there at once
    property real speed: 0

    function jump(): void { value = target; speed = 0; running = false }

    onCalmChanged: if (calm && running) { jump() }
    onTargetChanged: calm ? jump() : running = true
    onTriggered: {
        const t = Math.min(frameTime, 0.05), w = 2 * Math.PI / response, d = value - target, c = speed + w * d, e = Math.exp(-w * t);
        value = target + (d + c * t) * e;
        speed = (speed - w * c * t) * e;
        if (Math.abs(value - target) < 0.0005 && Math.abs(speed) < 0.005) { jump() }
    }
}
