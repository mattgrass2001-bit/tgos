# A desktop notice when an update was taken back at the start (E-222, D-110)

*Later, 2026-12-22:* the notices have a click that opens the dashboard's page Updates, the first start of a newer version is told too
(`updated`), and the last sentence of `not_started` names the page ([E-311](../updates-page/README.md), D-156).

Level: **UNIT**. Seen only with stand-ins for greenboot, rpm-ostree and the desktop's notification service. No PC, no VM.

## The gap

greenboot (0.16.4 to 0.16.7, which Bazzite ships) takes a new version back by itself after failed start-up health checks. When
GRUB starts another version than the loaded update, greenboot also makes that start permanent. In both cases it tells the person
only in `/etc/motd.d/boot-status`
([handler.rs, `handle_motd`](../boot-counting/sources/v0.16.4-handler.rs); [main.rs, `generate_motd_message`](../boot-counting/sources/main-2026-12-15-main.rs)).
That message shows in a terminal's login shell, not on a desktop. A player who never opens a terminal sees an update that did not
arrive and is told nothing. The journal line of `tgos-failed-updates record` (E-087) is not seen on a desktop either.
No desktop notice for this was found in Bazzite. That is a search, not a proof: one forum thread with "rolled back" in its
title was a rollback done by hand.

## What changed

- `image/files/usr/libexec/tgos/tgos-failed-updates`, `record`: greenboot runs it after every healthy start. It now always writes
  `/run/tgos/update-notice.json`. The file is 0644, in a folder that only root writes, and is replaced atomically:

  ```json
  {"format": "tgos-update-notice/1", "boot_id": "<this start's>", "kind": "...", "left": "0.1.9", "now": "0.1.8"}
  ```

  The `kind` field takes one of four values:

  | `kind` | When |
  |---|---|
  | `went_back` | greenboot went back after failed health checks, and the version left is on the list of versions that updates skip |
  | `went_back_unlisted` | greenboot went back, but the version is not on that list: the list could not be saved, or the second entry is no other image |
  | `not_started` | greenboot found that GRUB started another version than the loaded one: a version that could not start, or a choice in the boot menu (not put on the list, as before, D-036) |
  | `none` | nothing of the kind; written so that the notice knows this start was looked at |

  Versions are TGOS's number (`0.1.9`). When both have the same number, each gets the start of its digest. A note that cannot be
  written changes nothing else; the journal says so.
- `src/tgos/dashboard/notice.py`, `tgos-dashboard --update-notice`: started at the login by
  `packaging/dashboard/org.tgos.UpdateNotice.desktop` (XDG autostart, beside the status notice of E-135). It waits up to 600 s for
  the note of this start. It reads the note only if root alone could have written it (`sources.read_root_json`), and only if the
  note names this start's boot id. Then it shows one notice, with no button. It shows one notice per start and login, with a
  mark of its own in `$XDG_RUNTIME_DIR`.
  The status notice's code now shares the wait and the mark with it, and its behaviour is unchanged.

What the person reads:

- **went_back**: "TGOS went back to the previous version. The update 0.1.9 did not pass its checks at the start, so this PC runs
  0.1.8 again. Updates skip 0.1.9; the next version comes as usual."
- **went_back_unlisted**: the first two sentences only.
- **not_started**: "TGOS started the previous version. This start runs 0.1.8 instead of the update 0.1.9. Either the update could
  not start, or the previous version was chosen in the boot menu. The daily update can load it again. If the screen said "bad shim
  signature" at the start, see section 7.2 of TGOS's guide "Installing, updating and recovering TGOS". To keep the older of the two
  versions and skip the newer one, run: ujust tgos-updates back (it says what it will do and asks first)"

## Tests

- `tests/test_failed_updates.py`, section "the note for the desktop" (11 tests), and `tests/test_login_notice.py`, section "the
  update notice" (17 tests).
- 29 tests fail on the old code: 28 new ones, and one changed test that lists the files in `/run/tgos`
  ([old-code.txt](old-code.txt)).
- The tests use stand-ins: rpm-ostree's JSON and greenboot's journal lines as in the existing tests (E-087), and the Gio/GLib
  stand-ins of E-135.
- One test passes the note that `record` wrote to the notice, which checks both ends together.
- [mutants.py](mutants.py) plants 42 faults in the program, the notice, the command line, the installer script and the autostart
  entry. The tests catch all 42 ([mutants.txt](mutants.txt)). The harness first runs a copy without any fault, which must pass,
  and it refuses a fault that does not compile.

## The review's findings

An independent review (Sonnet) said "not ready", with no blocker ([review.md](review.md)).

| Finding | Answer |
|---|---|
| F-1 (medium): if the list cannot be saved (`/var` full or read-only), `record` stopped before the note | Fixed: the note is written all the same, as `went_back_unlisted` unless the version was already on the list on disk; then `record` fails as before, so the journal says why. Two tests, four planted faults |
| F-2 (medium): greenboot went back, but no other image is second (same image with other kernel parameters; running version not first): the desktop was told nothing | Fixed: `went_back_unlisted`, without the sentence that updates skip it |
| F-3 (low/medium): "the daily update loads it again, and the next restart tries it" | Changed to "The daily update can load it again." After greenboot's step the running version is the next start. That the daily update loads the update again is THEORETICAL (KI-115) |
| F-4 (low): two builds of one version gave "update 0.1.8 ... runs 0.1.8" | Fixed: each gets the start of its digest. `back` refuses such a pair and points to `hold` itself |
| F-5 (low): `back` keeps the older of the two versions, which need not be the running one | The text now says what `back` does ("keep the older of the two versions and skip the newer one") and that it asks first |
| F-6 (low, test gap): a boot id compared by its first 8 characters passed | A test with an id that differs only in its last character, for both notes; a planted fault for it |
| F-7 (low): logging out and in again within one start shows the notice again | As the status notice (D-062): one per start and login. Written down in D-110 |
| F-8 (low): XDG autostart does not run in the gamescope (Steam) session; with no note, the notice polls for 600 s at each login | Written down in D-110. Without a note the process only sleeps between reads |
| F-9 (low): the docstring and the journal line said the GRUB case is "not noted" | Both now say "not put on the list" and that the desktop is told |

## Not shown

- KDE Plasma's real notification service. Whether Plasma does something on a click on a notice without actions is **[UNTESTED]**.
- greenboot's real journal lines on a real way back. The lines were taken from its source, and its way back was seen once in a VM
  (E-170 case 8, before this change).
- How long greenboot's checks take before the note is written at a real start.
- The gamescope session.
