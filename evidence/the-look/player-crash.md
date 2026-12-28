# The bar crashed at the second media player (E-833, KI-479, 2026-12-26)

**On a real PC (PHYSICAL).** Developer build `f4896dde`, `qt6-qtdeclarative-6.12.1-1.fc45`, `plasma-workspace-6.8.4-2.fc45`. `plasmashell` ended with signal 11 in the same hundredth of a second in
which a media player came to the session bus for the second time since the sign-in. systemd started it again after two seconds. The calls, the newest first:

    removeOldBinding                                   libQt6Qml.so.6 + 0x52801d
    QQmlPropertyPrivate::setBinding
    QQmlBindPrivate::preEvalEntry                      libQt6QmlMeta.so.6 + 0x1772c
    QQmlBind::eval                                     libQt6QmlMeta.so.6 + 0x17d93
    QQmlBind::setObject                                libQt6QmlMeta.so.6 + 0x18495
    QQmlPropertyData::writeProperty
    QObjectPointerBinding::write
    ... the tray's list of parts has a new one: SystemTray::startApplet, DBusServiceObserver::serviceRegistered

The binding that was given back is the one on `QQuickItem.activeFocusOnTab`, and its target was freed.

**Why.** `Entry.qml` of the tray had `Binding { target: entry.applet?.compactRepresentationItem ?? null; when: target !== null; property: "activeFocusOnTab"; value: false }`, and the media player's
`Sign.qml` has `activeFocusOnTab: !owner.inTray`. A `Binding` keeps what the property had before, and by default gives it back when it ends. In Qt 6.12.1 (`src/qmlmeta/types/qqmlbind.cpp`) the
target that is destroyed is already null when `setObject(nullptr)` is called, so that call returns at once and the kept binding stays. At the next target `preEvalEntry()` finds that the value is the
expected one and installs the kept binding, which still points at the first target.

**In a container (UNIT).** KWin, Plasma's shell and the look on the unpacked base, without a graphics card; a program takes and leaves a name `org.mpris.MediaPlayer2.*` every two seconds, while notices come
and the start menu opens.

| The look of | Runs | Result |
|---|---|---|
| `842f3e39` | 2 | signal 11 both times. The second run noted when: at the second arrival, in `removeOldBinding` at the same place in the library as on the real PC |
| the repair | 1, with 17 arrivals | no crash, and nothing about the tray or the player in the shell's log |

**On a whole virtual PC (VIRTUAL).** The lab case `media-players-that-come-and-go` signs in, lets one player come and go, then twenty more every two seconds, with a notice every seven seconds.

| Version | Result |
|---|---|
| developer build `f4896dde`, as installed | [failed](player-crash/old.txt): the bar crashed four times, and at the end systemd did not start it again, so the bar stayed away |
| today's developer build with this repair | [passed](player-crash/new.txt), 6 of 6 checks: the same `plasmashell` before and after all players, no crash, nothing in the log |

**The repair on a real PC (PHYSICAL, E-853).** The same PC, read on 2026-12-28. The journal names each player that comes and goes, but not its kind; three of the departures fall on the second in which a browser was closed. A return is a player that comes when none is left.

| Developer build | Time | Returns of a player | Crashes of the bar |
|---|---|---|---|
| `f4896dde`, without the repair | 2026-12-26 00:26 UTC to 2026-12-27 19:10 UTC | 3 | 2, each in the second of a return: the one above, and one with the same calls on 2026-12-27 at 18:29:14 UTC |
| `e99f33e9`, with it | 2026-12-27 19:10 UTC to 2026-12-28 23:05 UTC, three starts | 6: 4 in one `plasmashell`, 2 in another | none |

**Not shown:** that each of these players would have crashed the bar without the repair.
