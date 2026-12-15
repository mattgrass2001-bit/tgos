# Round 4 of the everyday annoyances (E-113, D-053, KI-78)

**Level: UNIT.** Nothing was started as an image or on a PC. Base: `dev` at `d2e1140`.

## What is here

- `run.sh` reruns the checks in about half a minute: the new tests on this tree (18 pass), on an image without the new file (18 fail), against 17 mutants of `image/files/usr/bin/game-performance`, the file mode,
  and 6 mutants of the install loop in `image/build/build.sh` (a copy of the repository's folders is changed, never the real files). A mutant whose `sed` expression fails or changes nothing is reported as that, not as a result.
- `run-output.txt` is its output on the final tree.
- `review.md` is the independent reviewer's report on the first version (see below). Only two things were replaced (CLAUDE.md rule 4): the owner's first name, which it quoted from the removed section, by "the owner", and a third party's e-mail address inside a kernel-list link, by a note.

## What the round found (the reasons are in docs/linux-annoyances.md)

The coordinator named Discord and screen sharing on Wayland, audio crackle and latency, HDR, non-Steam launchers and shader stutter. Most of it is app, KDE or hardware matters with no confirmed cure, so the image was
not changed for them. The one change is `/usr/bin/game-performance`, a stand-in that starts the game as it is (D-053). The rest is written down in the page: what is known, from which source, and what a run on a PC
would need.

## The independent review of the first version

A reviewer who had not written the change read it at commit `bbfea7b` and wrote `review.md` (2 blockers, 7 faults, 5 wording, 8 notes). The first version held the `performance` power profile with
`powerprofilesctl launch` if it was there. What happened to each finding:

| Finding | What it said | What was done |
|---|---|---|
| F-0 blocker | The new `case` in `build.sh` made `tests/test_failed_updates.py` (which takes the first `case "$f" in` block of the loop) fail; the full suite had not been run | The skip rule is an `if`, with no `case`; the full suite was run again (see below) |
| F-3 blocker | "Flatpak starts apps with a cleared environment" is false: it passes the caller's environment unless `--clear-env` | Checked in `common/flatpak-run.c` and in `doc/flatpak-run.xml` (the manual): the reviewer is right. I had read `--clearenv` and `flatpak_run_get_minimal_env`, which only build the ld.so.cache environment and the sandbox's base, and did not follow the caller. The whole of section 16, its table row, and the statements in item 3, E-113 and KI-78 were removed; item 3 now says that the variables should reach a Flatpak launcher [UNTESTED] |
| F-1 fault | The base already sets `kernel.split_lock_mitigate=0` (E-125, PHYSICAL), so section E and KI-78 (c) asked for a decision that was moot | Checked: E-125, `evidence/physical/settings-2026-12-15.txt` and Bazzite's `60-kernel.conf` (one line). The section, the row and the known issue were removed; a short "Already handled" note took their place. E-125 was in the repository; I had seen the hit in a search and not read it |
| F-2 fault | A first name in a public file | Gone with section E; a search for the owner's first name over the changed files finds nothing |
| F-4 fault | Lutris is an RPM in the base (layer `rpm/lutris`), not a Flatpak | Checked in the manifest; the drives note now says so and keeps the Heroic Flatpak only |
| F-5 fault | The trial hold flips the profile; on tuned-ppd it switches TuneD's profile | Checked: tuned-ppd's `HoldProfile` calls `switch_profile` (`tuned/ppd/controller.py`). With F-6 this is why the hold was dropped (D-053, rejected alternative 2) |
| F-6 fault | The base's daemon is tuned-ppd and `powerprofilesctl` is probably absent | Checked: E-125's settings read lists `tuned-adm` and `busctl` and no `powerprofilesctl`; `tuned.spec` lists none in `%files ppd`. The stand-in now only starts the game |
| F-18 fault | The tests did not pin the held path's working directory, umask, environment and signals | The held path no longer exists; the remaining path has these tests (copied from the `gamemoderun` tests) and mutants for each |
| F-21 fault | Two runner mutants never ran (a `sed` that did not match, one that did not parse) | The runner now reports a failed or empty `sed` and every mutant of this version ran |
| F-7, F-8, F-9, F-13, F-14 wording | The source for "TuneD" was a note about profile files; the message said "no performance profile" when the cause was a missing tool; CachyOS's script also inhibits the screen lock and accepts `tlpctl`; row 15 and section 15 disagreed on "failed start"; the trial's text | Rewritten; section 15 says what the CachyOS script does and what the stand-in leaves out |
| F-10, F-11, F-12, F-15, F-16, F-17, F-19, F-20 notes | `timeout` without `-k`; the real client's argument parser; broken links to this folder; the check command needs `powerprofilesctl`; an option that D-050 had refused; a third party's address in a kernel link; surviving timing mutants; a dead replace in the `gamemoderun` test | Mostly gone with the held path or with section E; the links exist now; the dead `.replace` was removed from `tests/test_gamemoderun_shim.py` |

The reviewer's hosts for the forum threads, KDE's tracker, the kernel mailing list and Steam's issue tracker were refused, so it could not check the quotations from them. I read those pages through the fetch tool and
re-read the quoted words once more after the review (the Fedora moderator's "very likely hardware-specific", the PipeWire list's "almost gets rid of it", the Steam issue's `__GL_SHADER_DISK_CACHE_SKIP_CLEANUP` sentence,
the forum player's "I just tried that and the game failed to launch"); no second person has checked them.

## Checks on the final tree

- `tests/test_game_performance_shim.py`: 18 pass; all 18 fail on an image without the file.
- `tests/test_gamemoderun_shim.py` and `tests/test_failed_updates.py` pass with the changed install loop.
- Full suite, link check and the privacy scan of CLAUDE.md rule 4 are in E-113's row.
