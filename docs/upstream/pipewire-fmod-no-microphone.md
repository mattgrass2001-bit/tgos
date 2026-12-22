# PipeWire 1.6.12: a game with FMOD sound is reported to crash at start on a PC without a microphone

**Status: notes for the owner. Not reproduced, no fix written, nothing filed.** PipeWire does not accept issue texts, comments
or merge requests written by an AI ([the rules](README.md#what-each-project-says-about-ai)). So this is **not text to
paste**. Everything here is read from the report and the source (THEORETICAL).

## The fault, in short

[PipeWire #5624](https://gitlab.freedesktop.org/pipewire/pipewire/-/issues/5624) (2026-12-01, open on 2026-12-22): Project Zomboid
crashes at its start with PipeWire 1.6.12 and works with 1.6.11, on a PC without a microphone. The crash is
in FMOD, a sound library that many games contain. Whether other games with FMOD crash too is not known. TGOS 0.1.8's base has
exactly PipeWire 1.6.12 (`1.6.12-1.fc45`).

**This concerns games made for Linux.** A Windows game under Proton brings FMOD's Windows version, whose sound goes through Wine
instead (inferred, not tested).

## What changed, by the source

A PC without a microphone still has one kind of source: the "monitor" of each output, which records what is being played.

| | The name of the default source, if there is no microphone |
|---|---|
| PulseAudio | a monitor, or no name at all |
| PipeWire up to 1.6.11 | a monitor |
| PipeWire 1.6.12 and main | the placeholder `@DEFAULT_SOURCE@`, which is in no list of sources |

The change is commit `530e4ba54` in 1.6.12 (`8d93b779c` on main, merge request 2882; lost there in a rewrite and brought back by
`2f190a156`). It is intended: a program that asks for the
default microphone should not silently get a recording of everything that is played (asked for in PipeWire's issue 5585). A
program that looks the default source up by its name now finds nothing. That FMOD does this, and crashes on it, fits the report,
but it was not seen here.

## What a player can do

From the report, **[UNTESTED]** by this project:

- For a Steam game made for Linux, the launch option `FMOD_ALSA_DEVICE=pipewire %command%`.
- Or connect anything with a microphone: a headset, a webcam, a controller with one.

TGOS changes nothing about this ([D-190](../decisions.md#d-190), KI-220).

## If the owner wants to do something about it

Whether this project can add anything to #5624 depends on a run on a PC: a game with FMOD, once with and once without a
microphone, on PipeWire 1.6.12. With that, a comment in the owner's own words and the game's original log would help.
