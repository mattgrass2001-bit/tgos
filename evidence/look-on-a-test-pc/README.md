# The look on whole virtual PCs (E-1100), and the windows for Bluetooth and passwords (E-1101, E-1102)

The parts of the look went into `dev` before their run on a test PC ([KI-477](../../docs/known-issues.md#defects-in-tgos)). This is the record of those runs, and of the windows that nobody had looked at until then.

## The developer build 11779820 (E-1100, VIRTUAL)

[Run 52405006783](https://github.com/mattgrass2001-bit/tgos/actions/runs/52405006783), 2026-12-28, eight virtual PCs on GitHub's machines with the whole image `dev-g1177982` as it was published. No graphics card: the processor draws. The printed results are in [`1177982`](1177982).

| Job | Case | Result |
|---|---|---|
| [desktop](1177982/desktop.txt) | `the-look-on-the-desktop` | passed, 38 checks |
| | `the-notices-of-the-look` | passed, 22 checks |
| [windows](1177982/windows.txt) | `the-look-of-the-programs` | passed, 23 checks |
| | `the-windows-of-the-look` | 24 passed, 2 did not |
| [words](1177982/words.txt) | `a-program-that-crashes` | passed, 33 checks |
| | `typing-japanese-korean-and-chinese` | 6 passed, 2 did not |
| [notices](1177982/notices.txt) | `a-notice-waits-for-a-full-screen-program` | passed, 12 checks |
| | `a-crash-is-kept-and-told` | 42 passed, 1 did not |
| | `a-disk-that-had-errors-is-told-of` | 14 passed, 1 did not |
| [speed](1177982/speed.txt) | `the-look-answers-at-once` | 15 passed, 3 did not |
| [evening](1177982/evening.txt) | `the-everyday-programs-of-a-new-pc` | 43 passed, 3 did not |
| [apps](1177982/apps.txt) | `the-apps-that-are-not-kdes` | 32 passed, 2 did not |
| [layers](1177982/layers.txt) | `packages-of-ones-own-beside-the-everyday-programs` | 6 passed, 1 did not |

What stood behind the 15 checks that did not pass:

- **Twelve were faults of the cases.** They still expected the desktop from before the look or from before another part of it: a dashboard window under an older name, a notice whose two buttons had moved, the welcome window lying over the windows to measure, a harmless line of KWin's.
  The measurement of speed took the picture that KWin draws once more after the end of a movement for a hitch (pictures from before and after it are the same). An image has one time for all of its files, which `rpm -V` reports as a change. The Store's page was asked for by `gtk4-launch`, which adds a slash to
  the address; TGOS's own windows ask without it, and in the container the right page opened every time, also with a Store that had never been open. The languages for typing were set in a file that the desktop writes anew at the sign-in.
- **One limit did not fit the machine.** The overview of all windows is KWin's own screen and makes a picture of every window first: 109 ms on a processor, the limit was 100 ([interface-performance.md](../../docs/interface-performance.md#what-has-been-measured)).
- **Two are open.** After "Not Now" in the browser's window Firefox was downloaded all the same, and the two checks after it found a browser where none should be. In the container the button closes the window and ends the program. The case now asks for exactly that, right after the press.

The repaired cases have to pass on a whole build before their parts leave KI-477.

## Adding a Bluetooth device (E-1101, UNIT)

"Pair Device…" opened KDE's wizard: a page of text, a list without pictures and a "Next" button, in another shape than every other window. The window is ours now ([D-560](../../docs/decisions.md#d-560)). It was tried in a container with the real base's KWin, Plasma and GTK, and with a stand-in for BlueZ that plays an
adapter and six made-up devices ([`lab/bluetooth-stand-in.py`](../../lab/bluetooth-stand-in.py)), in light and dark, by automated input: a controller without a question, headphones that take two seconds, a keyboard that shows a code to type, a phone whose code has to be compared, an old device that wants a
PIN, one that refuses, Bluetooth that is off, that a switch keeps off, and a PC without an adapter. Closing the window at each step left nothing behind in the stand-in: no search, no agent, no half-finished pairing.

**Not shown:** a real Bluetooth adapter, a real device, and BlueZ itself.

## The password of a Wi-Fi or a VPN (E-1102, UNIT)

A new Wi-Fi asks for its password in the status panel, which is ours. KDE's own window comes when that password was wrong, for an office network, and for every VPN. The base's real `kded6` was made to ask with a stand-in for NetworkManager, for five of them: Wi-Fi, office Wi-Fi, OpenVPN with one and with two fields,
OpenConnect. Colors, fields and buttons already fit, because the style draws them. The words did not: "VPN secrets (work) dialog — KDED", "Authenticate Harbor Cafe", "Provide the secrets for the VPN connection", and in the bar the sign of an unknown program.
They say "VPN Sign-In", the network's name, "Sign in to use this VPN." and "That password didn't work. Try again." now ([D-561](../../docs/decisions.md#d-561)), and the bar shows a key. Looked at in light and dark with the compiled style.

**Not shown:** a real network, and VPNs of other kinds than these two.
