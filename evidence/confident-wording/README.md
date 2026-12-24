# What a player reads, checked for limits that nobody needs (E-780, 2026-12-24)

The rule and its reasons are in [D-390](../../docs/decisions.md#d-390).

## What was read

Every text that a player meets, line by line, on `dev` at `2f6bb7a9`: the dashboard (simple view, Advanced view, questions), what `tgos` and the `ujust` recipes print, the installer's pages, the list of 124 games, the README, `SECURITY.md`,
[the help page](../../docs/when-something-goes-wrong.md), [the guide](../../docs/install-and-recovery.md), the first half of [Protected Gaming Mode](../../docs/protected-gaming-mode.md), the notes of 0.1.10 and the two tools for a PC that does not run TGOS yet. The messages about closed games, crashes, graphics cards and failed
updates are worked on separately, by the same rule.

## What was found

| What the sentence did | Places |
|---|---|
| told how a thing was tested, or where not | 98 |
| carried [UNTESTED] on a step that a VM has shown, or that another maker's help page gives | 86 |
| repeated a limit that the page had told already | 37 |
| hedged, although the advice was the same either way | 36 |
| said what TGOS does not do, in place of what it does | 22 |
| other: weak verbs, answers to a question nobody asked, words that made TGOS small | 40 |
| **found in the first reading** | **319** |

A second reading tried to refute each of the 319 with the code and the records: 285 held, 32 got other words, 2 were wrong and were not made. It found 43 more. Then two reviewers read the finished texts beside the records. They found marks that had gone from steps nobody has tried (partitions of one's own beside a `/home` that stays, `ujust regenerate-grub`, a forgotten PIN, a Windows that
keeps its clock on UTC), and those are back; two sentences that said more than their source, and one of the pre-check for Windows that contradicted the line below it. A last review, of the same wording for the published pages, found six places in
[protected-gaming-mode.md](../../docs/protected-gaming-mode.md) that were behind the records: three marks on things that a VM or the real PC had shown, and three wrong version numbers. A few findings were left as they are, because they lie in the separate work named above or in the technical half of a document. On top of that, 66 titles of the
list of games opened with "Not run end-to-end by TGOS"; that a title was not played is what its status says.

## Before and after

| Where | Before | After |
|---|---|---|
| README, first box | TGOS is an early prototype. [...] Try it on a spare PC, not on the one you depend on. | Install TGOS on a spare PC, not on the one you depend on. The installation erases the disk you choose. [...] |
| Dashboard, Games | Open to Linux, not tried by TGOS | Open to Linux |
| Dashboard, a failed check that only TGOS asks for | Only TGOS asks for this. No anti-cheat is known to. | Only TGOS asks for this. |
| Dashboard, an old result | It's on. At least it was at the last check. | At the last check: It's on. |
| Dashboard, Secure Boot that enforces nothing | [...] is said to help. TGOS hasn't tried that. | On an MSI board, choose [...], whichever it has. |
| `tgos games` | This is no promise that a game lets you play: [...] | Whether a game lets you play is up to its publisher and its anti-cheat: [...] |

All sentences of the simple view, old and new, are in the history of [sentences.md](../simple-dashboard/sentences.md) and [examples.md](../simple-dashboard/examples.md).

## What stayed, on purpose

- The installation erases a disk, and which steps can cost Windows or files.
- One real PC has run TGOS, and the installer of 0.1.10 ran in virtual PCs only: once in the README, once in the guide, once in the notes.
- Which games need Windows, and that the publisher decides who may play.
- NVIDIA cards are untested, handhelds are not supported, and four ASUS boards stop with 0.1.10.
- No anti-cheat company has reviewed TGOS.
- Every result of a check, every warning, and "no answer" where there is none.
- [UNTESTED] on the steps that nobody has tried, not even in a VM.

## What keeps it so

`tests/test_player_texts.py` reads the strings of the programs and the four pages for players, and fails on phrases such as "as far as TGOS can tell", "no promise", "hasn't tried" and, in a program, [UNTESTED]; on the old texts 15 of its cases fail. It knows phrases, not meaning: a new way of saying the same has to be noticed by a reader. The last test holds the other half:
the facts that the README must say.
