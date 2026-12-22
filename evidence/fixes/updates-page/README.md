# The dashboard's Updates page, and a notice after an update (E-310 to E-312, D-155, D-156)

Level: **UNIT**. The window was also opened with real GTK in a cloud container (GTK 4.14, libadwaita 1.5, Xvfb, software
rendering), with stand-ins for rpm-ostree and pkexec. No TGOS system, no VM, no PC.

## The gap

`ujust tgos-updates back` (D-085) goes back from a version that causes trouble, but it needs a terminal. A player whose game
stopped working after an update has to know that the command exists, and that there was an update at all: the daily update loads
a version in the background and the next restart starts it without a word. The login notices of D-110 had no button, because the
dashboard showed nothing about updates.

## What changed

- `tgos-failed-updates status --json` gives what `status` says as one JSON object (`tgos-updates-status/1`), with what `back`
  would do: the two versions, whether a restart is needed, whether it is in effect already, or why it is not possible. The text of
  `status` is made from the same facts.
- The dashboard has a page **Updates** (`src/tgos/dashboard/updates.py`, and `build_updates` in `app.py`). It shows the running
  version, where updates come from, a version loaded for the next start, the daily update and the skipped versions, what to do when
  the PC does not reach the desktop, and links to the [help page](../../../docs/when-something-goes-wrong.md) and the release's
  notes. The button "Go back to TGOS X..." asks, then runs
  `pkexec /usr/libexec/tgos/tgos-failed-updates back-now DIGEST CHECKSUM`, as the terminal's `back` does.
- `org.tgos.updates.policy`: the password window says in words what is asked for, only for `back-now` (`exec.argv1`).
- `tgos-failed-updates record` notes the version of each healthy start in `/var/lib/tgos/last-start.json`. At the first healthy
  start of a newer TGOS version, the note for the desktop says `updated`, and the login notice shows "TGOS was updated to X".
- A click on any update notice opens the Updates page (`tgos-dashboard --page updates`), also in a window that is open already.
- The window lays out only the page on the screen (E-312).

## Pictures

From the real toolkit in the container, with a stand-in for rpm-ostree. The container has no systemd, so the line about the daily
update says that its timer is not there.

| Picture | State |
|---|---|
| [page-back.png](screens/page-back.png) | 0.1.9 runs, 0.1.8 is still on the PC |
| [question.png](screens/question.png), [restart-question.png](screens/restart-question.png) | the question, and what follows when pkexec succeeded |
| [page-ready.png](screens/page-ready.png) | 0.1.10 is loaded for the next start |
| [page-menu.png](screens/page-menu.png) | 0.1.8 was started from the boot menu, and 0.1.9 would start next |

## Tests

- `tests/test_failed_updates.py` (the JSON, the first start of a newer version), `tests/test_dashboard_updates.py` (the page's
  words and commands), `tests/test_dashboard_window.py` (what the buttons do, with stand-ins for GTK, so that it runs in CI) and
  `tests/test_login_notice.py`.
- On the code before (`dev` at `96493ca`) 44 tests of the two existing files fail, and the two new files cannot be loaded
  ([old-code.txt](old-code.txt)).
- [tools/faults.py](tools/faults.py) puts 66 faults into the new code, one at a time: all 66 make a test fail, and the tests pass
  without a fault ([faults.txt](faults.txt)). The first version of the tests, without the window's, let 36 of the reviewer's 84
  faults pass.
- The independent review and what came of it: [review.md](review.md).

## The frozen window (E-312)

Found while the page was tried in the container: after each button press, refresh and return to the window, the window did not
answer for about five seconds. `Adw.ViewStack` is homogeneous by default, so GTK laid out all pages each time, also the Games page
with its 53 titles. With `hhomogeneous` and `vhomogeneous` off it lays out the page on the screen.
[tools/redraw_time.py](tools/redraw_time.py), three runs each, in turn, on the same container
([redraw-time.txt](redraw-time.txt)): 4.5 to 5.0 s before, 0.16 s after. How long it took on a PC was not measured. Opening the
Games page still takes the time its own layout needs.

The release run draws the pages without a screen (`tgos-dashboard --screenshot`, `lab/dashboard-shots.sh`) and stops if it does not get
16 pictures. With this change the Games page was not laid out yet when its picture was due, and the picture was missing. `--screenshot` now
waits until a page is laid out. Without `--pages` it still draws the four pages the release run counts; `--pages updates` draws the new
one, once the answer of `tgos-failed-updates` is there. Seen in the container: 16 pictures in two runs. Found after the review, not
reviewed.

## In a lab VM (VIRTUAL)

[vm/](vm/README.md), on `dev` at `c0e5c10`, updated to a lab-only build of the same commit labelled 0.1.9: the note `updated` with
both versions at the first start and `none` at the next; `status --json` as the user; the page drawn by the image's GTK 4.24.2 and
libadwaita 1.10.0; polkit's text for `org.tgos.updates.back` in pkexec's text agent; and the button's privileged step,
`back-now` as root, which left the same state as `ujust tgos-updates back`.

## Not shown

- polkit's graphical password window, a click on the page's button, KDE Plasma's notifications, a restart from the page.
- Anything on a PC, or a real 0.1.9 release.
