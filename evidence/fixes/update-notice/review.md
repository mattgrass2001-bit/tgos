# Independent review of E-222 (Sonnet, 2026-12-15), as written

Paths of the reviewer's scratch copies are replaced by `<copy>` and `<worktree>`. The answers to each finding are in [README.md](README.md#the-reviews-findings).

# Review of E-222 (desktop notice for greenboot's way back / GRUB's fallback)

Method: read the diff, tgos-failed-updates (record/tell/plan/back), notice.py, sources.read_root_json, greenboot v0.16.6 sources; ran the
187 tests on a copy (<copy>, all pass) and tried 9 own planted faults on that copy (8 caught, 1 survived, see F-6).
Nothing in <worktree> was changed. All of it is UNIT-level reading; nothing seen on hardware or in a VM.

## Findings

F-1 (medium) image/files/usr/libexec/tgos/tgos-failed-updates, record(): `save(entries)` is not guarded and runs before `tell()`.
  If saving the list fails (full /var, read-only /var), record raises, no note is written, and greenboot's way back is told to nobody
  at the desktop: the case the notice exists for. The notice then waits its 600 s and ends silently. Found by reading (save() has no
  try, tell() is after it); no test covers "save fails, note still written". Fix: write the note (kind "went_back" only if the entry
  is on the list, else a variant without "Updates skip") in a `finally`/after catching OSError from save, or a separate wording
  "went back; could not be noted".

F-2 (medium) same file, record(): when greenboot's line is there (`said`) but `failed_one()` gives None (same image with other
  kernel parameters, running deployment not first, no digest), kind is "none". The person was taken back by greenboot and the desktop
  says nothing; only the journal does ("nothing noted"). Same for a way back whose "left" entry cannot be told. Fix: kind "went_back"
  with left "" and wording without "Updates skip", or a third kind.

F-3 (low/medium) src/tgos/dashboard/notice.py update_notice_for(), "not_started" text: "The daily update loads it again, and the next
  restart tries it." In the GRUB case greenboot has swapped the first two entries (handle_rollback Forced), so the update is the SECOND
  entry; the next restart starts the previous version again, not the update. It is tried only after the daily update stages it again,
  and whether bootc stages a digest that already sits in the rollback slot is UNTESTED (KI-115 states it as fact but it is THEORETICAL).
  Said here as fact to a new user. Fix: "The next daily update may load it again; then the restart after that tries it" and mark as
  not seen; or leave the sentence out.

F-4 (low) update_notice_for(): both versions can look the same. short() reduces a TGOS version to "0.1.8"; failed_one() only needs a
  different digest, so two builds of one TGOS version (developer builds) give "The update 0.1.8 did not pass its checks ... runs 0.1.8
  again. Updates skip 0.1.8". Misleading, and a person new to Linux cannot tell which. Also `back` refuses this pair (vb == vo), yet
  the not_started text sends the person to `ujust tgos-updates back`, which then says "cannot be told which is newer". Fix: if the
  short names are equal use the full version (<=64 chars) or add the digest prefix; mention `hold` in that case.

F-5 (low) not_started + `back`: plan() always leaves the NEWER TGOS version. If the booted version is newer than the second entry
  (a person who chose a newer entry, or a failed forced swap where booted is not first), `back` goes to the other one while the notice
  says "To stay on this version and skip the update". Also when greenboot's forced swap FAILED (handle_rollback Err, logged by greenboot),
  booted is the second entry, failed_one() is None and the text becomes generic ("that was loaded"), but `back` then does work (restart
  needed, back() says so; the notice does not). Fix: wording "to keep the older version", and say that a restart may be needed.

F-6 (low, test gap) tests accept a note whose boot_id only matches in the first 8 characters. Planted fault in <copy>:
  `of_boot(data) == me` -> `str(of_boot(data))[:8] == me[:8]` in notice._wait: 187 passed. (Not exploitable by a user, since the note
  is root-only; the boot id check is the only defence against a stale note of another start and it is tested only with unrelated ids.)
  Fix: one test with an id that differs in the last character, for both the status and the update note.

F-7 (low) notice.py/main: one notice per login SESSION, not per start. The mark is in $XDG_RUNTIME_DIR, removed when the last session
  ends; the note stays in /run for the whole start. Log out and in again (same start) shows "went back"/"started the previous version"
  again, with the text "this start". Same as D-062's notice, but there the verdict is still true. Fix: accept and say so in the
  decision, or keep a mark in /run/user that outlives the session (not possible) or in /run/tgos written by the notice (not possible,
  unprivileged). Probably accept.

F-8 (low) the notice is an XDG autostart entry, so it is never shown in Bazzite's Steam/gamescope session (Deck-style login), which is
  a main use of the image. The same holds for the login notice; docs should say "desktop session only". Also on a start where
  record never ran (health check not reached, journalctl fails: greenboot_said() raises, unguarded), the process polls for 600 s per login
  for nothing. Harmless.

F-9 (low) comment drift: the module docstring of tgos-failed-updates still says "When greenboot instead finds that GRUB started
  another version ... that is not noted", and the log line "greenboot kept the version that GRUB started ...: not noted". Both are about
  the skip list and are right, but now the desktop IS told; add "not on the list, but told to the desktop". UPDATE_NOTE in notice.py is
  bound at import (sources.RUN_DIR / ...), so a test that patches sources.RUN_DIR does not move it (tests patch notice.UPDATE_NOTE?
  not checked).

## Checked and found sound

- "Updates skip X" for went_back: `other` is only chosen when `said`, and its digest is on the list after save (appended or already there).
  The test "a way back that lists nothing does not tell ..." covers the other direction. Boot-menu choice by a person is never on this path.
- Trust: read_root_json refuses a non-root or group/other-writable /run/tgos or file, a symlink (O_NOFOLLOW), a non-regular file, > MAX_JSON.
  /run/tgos is root 0755 (tmpfiles, RuntimeDirectory), the note is 0644 and replaced atomically; boot id compared to /proc's, with the
  same strip on both sides. Versions are accepted only as printable str <= 64; body is markup-escaped when the service says
  "body-markup". No path for another user to put text into the notice. rpm-ostree's version of a third-party image could carry
  deceptive text (<= 64 chars) but that is root-chosen content of a signed image.
- Robustness: record's tell() catches OSError only (BOOT_ID decode errors are ValueError, theoretical); greenboot's green.d wrapper
  has `|| true`, so the health check never fails by this. Temp file is removed on BaseException; a hard kill leaves `.update-notice.*`
  in /run (gone at restart). Note comes after save(), so nothing about the list changed.
- Refactor of the status notice: wait_for_status/main/show/mark_path keep behaviour (same reads, same mark name "login-notice-<id>",
  signals still subscribed when opens_dashboard; STATUS_SNAPSHOT is read at call time as before).
- Rules: no personal data in the diff (grep from CLAUDE.md found nothing); no literal `rpm-ostree|bootc rollback/switch|ostree admin
  deploy/set-default` added under image/ (grep of the diff; the build's rollback-check.py itself needs an image tree and was not run
  here: it prints "usr/bin/bazzite-rollback-helper is not TGOS's file" in this checkout, which is unrelated).
- Overclaim: the new texts in the docs/evidence say UNIT; the notice text itself says nothing about hardware.

## Other planted faults tried (copy only)
note's `now` = the left version (caught, 2 fail); not_started left falls back to running (caught); went_back with a button (caught);
64 -> 65 chars (caught); 600 -> 60 s wait (caught); `back` -> `hold` in text (caught); extra key in note (caught);
boot id prefix only (SURVIVED, F-6).

## Verdict: not ready
Nothing here is a blocker, but F-1 and F-2 make the notice silent in exactly the two states it is for, and F-3 states an untested
behaviour as fact. Fix F-1 to F-4 (small), add the F-6 test, then ready.
