#!/usr/bin/python3
"""Draws the sound theme "tgos": python3 sounds.py OUT   (OUT is usr/share/sounds; only Python's own library, and the same bytes every time)

Soft struck notes of one voice, all from one scale (D major without its half steps), so that two at once go together. Up means "here is something", down means "it is gone" or
"it went wrong", the same note twice means "look at this". Each is quieter than the same sound of KDE's Ocean, none is longer than 0.8 s, and nothing
sounds at the sign-in and the sign-out unless a person turns it on in Settings (KDE's own choice).
The files are .wav: the sound theme specification allows it, libcanberra plays it, which is what KDE's and GTK's programs ask, and the base has nothing that writes Vorbis in a build.
"""
import array
import math
import os
import sys
import wave
from pathlib import Path

RATE = 24000                                         # nothing here is higher than 5 kHz
D4, E4, FS4, A4, B4, D5, E5, FS5, A5 = 293.66, 329.63, 369.99, 440.0, 493.88, 587.33, 659.26, 739.99, 880.0
# a struck bar of wood: the overtones are weaker and gone sooner than the note itself
VOICE = (1, 1.0, 1.0), (2, 0.16, 0.6), (3, 0.05, 0.4), (4, 0.07, 0.22)

# name: (peak in dB below full, length in s, [(note, start in s, fade in s, strength)]). The fade is the time after which a note has 37 % of its strength
SOUNDS = {
    "message-new-instant": (-14, 0.62, [(A4, 0, 0.13, 0.8), (D5, 0.095, 0.16, 1)]),
    "dialog-information": (-16, 0.5, [(D5, 0, 0.14, 1)]),
    "dialog-question": (-14, 0.62, [(D5, 0, 0.1, 0.85), (E5, 0.11, 0.16, 1)]),
    "dialog-warning": (-15, 0.6, [(FS4, 0, 0.09, 0.9), (FS4, 0.15, 0.14, 1)]),
    "dialog-error": (-13, 0.72, [(A4, 0, 0.12, 0.9), (E4, 0.13, 0.19, 1)]),
    "device-added": (-16, 0.42, [(D4, 0, 0.07, 0.8), (A4, 0.07, 0.11, 1)]),
    "device-removed": (-16, 0.42, [(A4, 0, 0.07, 1), (D4, 0.07, 0.11, 0.9)]),
    "trash-empty": (-16, 0.46, [(A5, 0, 0.05, 0.6), (FS5, 0.055, 0.05, 0.75), (D5, 0.11, 0.1, 1)]),
    "bell-window-system": (-16, 0.24, [(B4, 0, 0.06, 1)]),
    "screen-capture": (-17, 0.2, [(A5, 0, 0.018, 1), (E5, 0.075, 0.025, 0.9)]),
    "audio-volume-change": (-21, 0.09, [(D5, 0, 0.018, 1)]),
}
# further names that the programs of the system ask for. A name that is not here comes from Ocean: an alarm and a call have to last
ALSO = {
    "message-new-instant": "message message-new-email message-attention message-highlight message-sent-instant theme-demo",
    "dialog-information": "complete complete-media-burn completion-success outcome-success battery-full",
    "dialog-question": "dialog-warning-auth window-question",
    "dialog-warning": "battery-caution window-attention",
    "dialog-error": "dialog-error-serious dialog-error-critical battery-low complete-media-error outcome-failure suspend-error",
    "device-added": "power-plug network-connectivity-established desktop-login",
    "device-removed": "power-unplug network-connectivity-lost desktop-logout",
    "bell-window-system": "bell",
    "screen-capture": "camera-shutter",
    "audio-volume-change": "completion-fail completion-partial completion-rotation button-pressed button-pressed-modifier",
}
# An empty file of this name keeps the search from going on in Ocean. Not for desktop-login: KDE asks for it only when a person has turned that sound on, and its service
# plasma-startupsound fails at every sign-in when the theme then says no
SILENT = "service-login", "service-logout"
IN, OUT = 0.005, 0.05                                # the start of a note and the end of a file are rounded: a corner there is a click

INDEX = """# Written by packaging/look/draw/sounds.py
[Sound Theme]
Name=TGOS
Inherits=ocean,freedesktop
Directories=stereo

[stereo]
OutputProfile=stereo
"""


def ease(x: float) -> float:
    """From 0 to 1 without a corner."""
    return (1 - math.cos(math.pi * min(1.0, max(0.0, x)))) / 2


def samples(peak: float, length: float, notes: list) -> array.array:
    count = round(RATE * length)
    wave_ = [0.0] * count
    for note, start, fade, strength in notes:
        first = round(RATE * start)
        for i in range(first, count):
            t = (i - first) / RATE
            wave_[i] += strength * ease(t / IN) * math.fsum(level * math.exp(-t / (fade * keeps)) * math.sin(2 * math.pi * note * n * t) for n, level, keeps in VOICE)
    wave_ = [x * ease((count - 1 - i) / RATE / OUT) for i, x in enumerate(wave_)]
    scale = 32767 * 10 ** (peak / 20) / max(map(abs, wave_))
    data = array.array("h", (round(x * scale) for x in wave_))
    if sys.byteorder == "big":
        data.byteswap()
    return data


def main(out: Path) -> None:
    at = out / "tgos/stereo"
    at.mkdir(parents=True, exist_ok=True)
    (out / "tgos/index.theme").write_text(INDEX)
    for name, sound in SOUNDS.items():
        with wave.open(str(at / f"{name}.wav"), "wb") as file:
            file.setparams((1, 2, RATE, 0, "NONE", "not compressed"))
            file.writeframes(samples(*sound).tobytes())
        for other in ALSO.get(name, "").split():
            link = at / f"{other}.wav"
            link.unlink(missing_ok=True)
            os.symlink(f"{name}.wav", link)
    for name in SILENT:
        (at / f"{name}.disabled").write_bytes(b"")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
