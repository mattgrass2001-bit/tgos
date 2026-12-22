# `ujust tgos-updates status`: what updates do on this PC (E-223, D-111)

Level: **UNIT**. Seen only with stand-ins for rpm-ostree and systemctl. No PC, no VM.

## The gap

`ujust tgos-updates` without a word follows the tested versions. On a PC that is held on a version, or that follows the
developer builds, it changes where updates come from. A person who only wanted to know what updates do had no command for it.
`sudo bootc status` shows addresses and digests. It does not say "held" or "developer builds", and it shows neither the versions
that updates skip (D-036, D-085) nor whether the daily update is on.

## What changed

- `image/files/usr/share/ublue-os/just/60-custom.just`, recipe `tgos-updates`: the word `status` starts
  `/usr/libexec/tgos/tgos-failed-updates status` at once, as the person, before the recipe reads anything and without `pkexec`.
  The usage line names it.
- `image/files/usr/libexec/tgos/tgos-failed-updates status` (`show_status()`): it asks `rpm-ostree status --json`,
  `systemctl is-active` of the updaters' units and `systemctl show` of `uupd.timer` and `uupd.service`. It reads
  `/usr/lib/tgos/data/update-source.json` and the list of skipped versions. It writes nothing and needs no root.

What a held PC with one skipped version shows (stand-ins; the times are systemd's own text, here made up):

```text
What updates do on this PC. Nothing is changed.
Running: TGOS 0.1.8
Updates follow: nothing newer: held on version 0.1.8 of the desktop image (`ujust tgos-updates hold`).
Nothing is loaded for the next start.
Versions that updates skip:
  - 0.1.9 (bbbbbbbbbbbb), left with `ujust tgos-updates back` on 2026-12-15
Daily update: on, next run Wed 2026-12-16 04:00:00 CST; last run ended Tue 2026-12-15 04:03:12 CST, successfully.
To change it: `ujust tgos-updates back`, `hold`, `dev`, `nvidia` or `desktop`, as section 6 of TGOS's guide "Installing, updating and recovering TGOS" says; `ujust tgos-updates` alone follows the tested versions again.
```

The address in words (`follows()`), judged by the running image's `data/update-source.json`:

| Address | Words |
|---|---|
| `tgos:stable`, `tgos-nvidia:stable` | the tested versions of the desktop (NVIDIA) image |
| `tgos:0.1.8` | nothing newer: held on version 0.1.8 |
| `tgos-dev:latest`, `tgos-nvidia-dev:latest` | the developer builds, made before any test has run on them |
| any of TGOS's repositories with `@sha256:<64 hex>`, with or without a tag | nothing newer: held on one (developer) build, and the start of its digest |
| one of the above without the transport `ostree-image-signed:` | the same words, and "WITHOUT a check of TGOS's signature" |
| anything else (`tgos:latest`, `tgos-dev:0.1.8`, `tgos-nvidia-open:stable`, Bazzite's own, no image) | the address, "which is not an address that TGOS publishes to", and that `ujust tgos-updates` brings the tested versions back |

The daily update (`daily()`), from `uupd.timer`'s `LoadState`, `UnitFileState` and `ActiveState` and `uupd.service`'s state.
`ujust toggle-updates` changes the timer's `UnitFileState` only, without `--now` ([sources](sources/README.md)), so the two are
told apart:

| Timer | Words |
|---|---|
| masked | switched off for good: no update comes by itself |
| not loaded, or systemd does not answer | its timer is not on this system, or systemd does not answer |
| enabled and active | on, next run ... |
| enabled, not active | on from the next start (it is not running now) |
| not enabled, active (just after `ujust toggle-updates`) | on until the next restart, then off |
| not enabled, not active | switched off; `ujust toggle-updates` turns it on again from the next start |

Then the service: "it runs now", "its last run failed, and it tries again within a minute" (`Restart=on-failure`), "last run ended
..., successfully" or "with an error (...)", or "no run since the PC started".

## Tests and planted faults

- 70 new tests (`tests/test_failed_updates.py`, section "what updates do on this PC"; one in `tests/test_update_source.py` that
  runs the recipe's body with bash) and one changed test (the usage line). All 71 fail on dev `0a6cb5c`, before the change,
  and the 348 others pass ([output](old-code.txt)).
- [mutants.py](mutants.py) plants 51 faults, each in a copy of the repository, and runs both test files. A copy without a fault
  runs first and must pass. A fault in the Python program that does not compile, or one in the recipe that `bash -n` refuses,
  counts as void, not as caught. Result: 51 of 51 caught ([mutants.txt](mutants.txt)). Rerun from the repository's root:
  `python3 evidence/fixes/updates-status/mutants.py > evidence/fixes/updates-status/mutants.txt` (about fifteen minutes).
  The first full run missed one of the 51: an update in the state `deactivating` not counted as running. The stand-in for
  `systemctl is-active` answered "active" for every running unit, so that state never reached the program. It now answers
  the state that the test names, and two more states (`reloading`, `refreshing`) are tested.
- Not planted, because no test can tell them from the right code: dropping `--no-pager` (systemctl does not page into a pipe),
  `active and` in the next run's words (the words are used only in branches where the timer is active), and
  `state.startswith("masked")` next to `LoadState == "masked"` (systemd reports both for a masked unit).

## Review and answers

An independent reviewer (Sonnet, who had not written the code) read the first version and said "not ready": 4 medium findings,
3 low, no blocker ([report](review.md)).

| Finding | Answer |
|---|---|
| M1: "An update is running right now." when systemctl fails, because `updating()` takes "cannot tell" for "busy" | Fixed: `status` asks `systemctl is-active` itself; on an error it says "Whether an update runs right now cannot be told: systemctl does not answer." Tests for a missing systemctl and a timeout |
| M2: an exception's text when rpm-ostree hangs or fails | Fixed: "rpm-ostree does not answer (it took too long / it gave an error), so nothing can be said. Nothing was changed. Try again in a minute", exit 1, nothing in the journal. Tests for a timeout, an error, a missing program and output that is no JSON |
| M3: "on" from the timer's `ActiveState` alone; a masked timer called missing | Fixed: `UnitFileState` decides what happens after a restart, `ActiveState` what happens now (the table above); a masked timer is "switched off for good". `ujust toggle-updates` was read in its source: it changes only the first |
| M4: no tests for the next start told by identity, a disabled but running timer, the service states `active` and `deactivating`, a registry's port | Added: two developer builds with one version number, the same build under another address, all timer states of the table, the service states, and a registry with a port in a stand-in address file |
| L1: digest pins with a tag, addresses without the signature check, `tgos-nvidia-open` | Digest pins with or without a tag are "held on one build"; a pin that is no full digest is "not an address that TGOS publishes to". An address without `ostree-image-signed:` gets "WITHOUT a check of TGOS's signature". `tgos-nvidia-open` is not published (the workflows build `tgos` and `tgos-nvidia`), so it stays "not an address that TGOS publishes to"; the words now say what `ujust tgos-updates` does instead of sounding like an alarm |
| L2: wording: digests in every line, one long line for the list, a guide reference with no name, `toggle-updates` unverified, a damaged list shown as "none", `tgos status` vs `tgos-updates status` | Digests only for developer builds (all carry one number); the list has one line per version; the guide is named by its title; `toggle-updates` read in Universal Blue's source and saved ([sources](sources/README.md)), still **[UNTESTED]** on TGOS; a damaged list is said to be damaged ("while it is, updates skip nothing"). The two `status` words stay: the recipe's help says "see what updates do on this PC" |
| L3: "no run since this start" can be read as "never ran" | Now "no run since the PC started (`journalctl -u uupd.service` lists earlier ones)" |

Found while fixing, not by the review: a version that is not TGOS's (stock Bazzite after a switch by hand) was called "TGOS
43.20261201"; it is now "43.20261201 (not a TGOS version)".

## Not shown

- The real output of `rpm-ostree status --json` and `systemctl show` on a PC, with a person's rights: **[UNTESTED]**.
- `ujust toggle-updates` on TGOS: **[UNTESTED]**; only its source was read. *Later, 2026-12-22 (E-313):* the command is not in the image at
  all. Bazzite's own `10-update.just` has only `update`, `changelogs` and `changelogs-testing`
  ([what was read](sources/README.md#the-image-itself-e-313)). `status` now names `sudo systemctl enable --now uupd.timer`.
- During the minute in which `uupd.service` waits to try again, `systemctl is-active` says "activating", so the output also says
  that an update runs (D-111, consequences).
