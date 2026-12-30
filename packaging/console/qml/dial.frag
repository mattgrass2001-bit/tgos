#version 440
// The ring between the desktop and console mode: a dial that lights up from cold to hot, and goes out the same way. Everything is one function of the time, so the part of Qt that draws can go on with it alone.
layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;
layout(std140, binding = 0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    float t;                // beats since it began to move. Look.qml says how long one is
    float away;             // 0: it is there, 1: it has grown past the edges of the screen
    float back;             // 1: to the desktop. It is lit at first, and goes out
    float wide;             // the width of the screen in heights
    float grain;            // the height of one dot of the screen in heights
    float span;             // the height of `emblem` in heights
};
layout(binding = 1) uniform sampler2D emblem;                   // the shield, and the word below it
const float PI = 3.14159265, HALF = 2.35619449;                // three quarters of a circle, open below
const vec3 GROUND = vec3(0.027, 0.035, 0.051), COLD = vec3(0.14, 0.41, 0.90), WARM = vec3(1.0, 0.62, 0.30), HOT = vec3(1.0, 0.23, 0.10);

float ease(float x) { x = clamp(x, 0.0, 1.0); return 1.0 - pow(1.0 - x, 3.0); }
float dot_;                                                     // the height of one dot, at the size that the ring has now
float line(float d, float w) { return clamp((w - abs(d)) / dot_ + 0.5, 0.0, 1.0); }
vec3 heat(float s) { return s < 0.55 ? mix(COLD, WARM, smoothstep(0.12, 0.55, s)) : mix(WARM, HOT, smoothstep(0.55, 0.92, s)); }

void main() {
    float size = 1.0 + 3.6 * away * away;
    dot_ = grain / size;
    vec2 p = (qt_TexCoord0 - 0.5) * vec2(wide, 1.0) / size;
    float r = length(p), turn = atan(p.x, -p.y), s = (turn + HALF) / (2.0 * HALF);
    float up = ease((t - 0.16) / 0.72), lit = mix(up, 1.0 - ease((t - 0.30) / 0.55), back);
    float there = smoothstep(0.02, 0.24, t);                    // the dial itself
    float inside = step(0.0, s) * step(s, 1.0);
    float peak = (1.0 - back) * smoothstep(0.55, 0.86, t) * (1.0 - 0.55 * smoothstep(0.86, 1.5, t));
    vec3 c = vec3(0.0);

    // the band with round ends, the light around it and at its end. `d` is how far the nearest lit point of it is
    float R = 0.268, head = (lit * 2.0 - 1.0) * HALF, near = clamp(turn, -HALF, head);
    vec2 tip = R * vec2(sin(head), -cos(head)), first = R * vec2(-sin(HALF), -cos(HALF)), most = R * vec2(sin(near), -cos(near));
    float d = min(length(p - most), min(length(p - tip), length(p - first))), glow = smoothstep(0.0, 0.05, lit);
    vec3 h = heat(mix(clamp(s, 0.0, lit), max(clamp(s, 0.0, lit), 0.86), peak * 0.75)), hh = heat(lit);
    c += vec3(0.075) * line(r - R, 0.0013) * inside;
    c += (h * line(d, 0.0032) * 1.05 + h * exp(-d * 62.0) * 0.34 + h * exp(-d * 12.0) * 0.12) * glow;
    float e = length(p - tip), moving = glow * (1.0 - smoothstep(0.86, 1.0, t) * (1.0 - back));
    c += (hh * exp(-e * 34.0) * 0.9 + vec3(1.0) * exp(-e * 190.0)) * moving;

    // the marks around it, every fifth one longer
    float n = 60.0, i = clamp(floor(s * n + 0.5), 0.0, n), off = (s * n - i) / n * 2.0 * HALF * r;
    float large = 1.0 - step(0.5, mod(i, 5.0));
    float mark = line(off, 0.0011 + 0.0006 * large) * clamp((r - 0.288) / dot_, 0.0, 1.0) * clamp((0.300 + 0.012 * large - r) / dot_, 0.0, 1.0) * step(-0.004, s) * step(s, 1.004);
    float fresh = exp(-max(0.0, lit - i / n) * 9.0);
    c += (1.0 - smoothstep(0.1, 0.7, away)) * mark * mix(vec3(0.13), heat(mix(i / n, max(i / n, 0.86), peak * 0.75)) * (0.62 + 0.9 * fresh), step(i / n, lit + 0.001) * glow);

    // when it is full: a wave that runs out of the picture, and the room takes its color
    float w = clamp((t - 0.80) / 0.75, 0.0, 1.0), run = 0.30 + 1.0 * ease(w);
    float wave = (1.0 - back) * step(0.001, w) * (1.0 - w) * (1.0 - w);
    c += mix(WARM, HOT, 0.6) * (exp(-abs(r - run) * 90.0) * 0.55 + exp(-abs(r - run) * 9.0) * 0.16) * wave;
    float haze = 1.0 - smoothstep(0.0, 0.28, away);
    c += HOT * exp(-r * r * 5.0) * 0.10 * peak * haze;
    c += COLD * exp(-r * r * 7.0) * 0.10 * haze * mix(1.0 - peak, 1.0, back);

    // the way through it: what lies behind shows inside of the ring, which grows until it is past the edges
    float open = smoothstep(0.0, 0.28, away) * (1.0 - smoothstep(R - 0.0045, R - 0.0015, r));
    c *= mix(there, 1.0, back) * (1.0 - smoothstep(0.80, 1.0, away)) * (1.0 - 0.55 * open);
    float a = mix(smoothstep(0.0, 0.26, t), 1.0, back) * (1.0 - open);
    float noise = (fract(sin(dot(gl_FragCoord.xy, vec2(12.9898, 78.233))) * 43758.5453) - 0.5) / 255.0;      // no steps in the soft light
    vec3 light = c / (1.0 + 0.35 * max(c.r, max(c.g, c.b)));
    vec4 all = vec4(GROUND * a + light + noise * a, a);

    // the shield and the word. They are gone before the ring has grown: `gone` is how long it has been growing, in beats
    vec2 q = (qt_TexCoord0 - 0.5) * vec2(wide, 1.0);
    float gone = back > 0.5 ? 0.0 : 0.75 * pow(max(away, 0.0) * 0.25, 1.0 / 3.0), word = step(0.13, q.y);
    float grow = back > 0.5 ? 1.15 - 0.15 * ease((t - 0.30) / 0.35) : (0.86 + 0.14 * ease((t - 0.22) / 0.40)) * (1.0 + 0.5 * clamp(gone / 0.3, 0.0, 1.0) * clamp(gone / 0.3, 0.0, 1.0));
    float seen = back > 0.5 ? clamp((t - mix(0.30, 0.36, word)) / 0.16, 0.0, 1.0) : clamp((t - mix(0.22, 0.50, word)) / mix(0.22, 0.25, word), 0.0, 1.0) * (1.0 - clamp(gone / 0.18, 0.0, 1.0));
    vec2 at = q / mix(grow, 1.0, word) / span + 0.5;
    vec4 e_ = texture(emblem, at) * seen * step(0.0, min(min(at.x, at.y), min(1.0 - at.x, 1.0 - at.y))) * step(0.5, abs(step(0.13, (at.y - 0.5) * span) - word) < 0.5 ? 1.0 : 0.0);
    fragColor = (all * (1.0 - e_.a) + e_) * qt_Opacity;
}
