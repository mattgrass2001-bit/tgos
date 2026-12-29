# Texts written for adults who use computers (E-1095, D-555)

2026-12-28. Level: UNIT. Nothing was booted, and no screen was looked at.

## What was asked of every text

No explanation of computing basics, no soothing or praise, no childish comparison. Warnings about data loss, real
limits, what differs from Windows, and short explanations of TGOS, Linux and security terms stay
([D-555](../../docs/decisions.md#d-555)).

## What was read

The README, `SECURITY.md`, `NOTICE`, the guide, the help page, the protected-mode page, the hardware test page, the game
list, the release notes of 0.1.8 to 0.1.10, the developer documents, and the strings that `src/`, `image/files/`,
`packaging/` and the player's tools show. The largest developer documents were searched for phrases and not read in full.

## What changed

- The README no longer says what an operating system is, and no longer compares an anti-cheat with a guard.
- The help page and the guide no longer say what a terminal or a firmware setup is, or to press Enter after a command.
- Program texts: the dashboard's help on commands, "the guard for system programs" and its like (now the names of the
  things, with a short explanation where a decision hangs on it), "just" before an instruction, "You're set", and advice
  to "delete a game that you don't play" (now "free some space").

## Not changed

- The developer documents: nothing in them was found to talk down.
- The release notes: nothing in them was found to talk down. Their GitHub pages still have older words
  (British spelling, and for 0.1.10 more talk of limits) until somebody pastes `release/notes-*.md` there.
- The installer's texts (`image/installer/`): one borderline line, in the page for a user without a password.
- Raw records under `evidence/`, the records of decisions and known issues, and the project brief.

## Checks

- `tests/test_player_texts.py` fails on the clearest phrases. Its new cases fail on the texts from before this change
  (six files) and pass after it.
- Two reviews by readers who had not made the changes, one of the documents and one of the program texts. A third read
  the developer documents. Their findings were followed.
- The pages `evidence/simple-dashboard/examples.md`, `evidence/simple-dashboard/sentences.md` and
  `evidence/why-game-quit/examples.md` were generated again and differ only in the changed words.
