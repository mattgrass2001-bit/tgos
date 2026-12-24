# The way back does what was approved, and names what goes with it (E-729, E-730, E-737)

For the version after 0.1.10, 2026-12-23. Level: UNIT. Nothing here ran with the real ostree, rpm-ostree, greenboot or a password window. Going back ran later with the real ostree and rpm-ostree in a VM (VIRTUAL, E-736,
[outputs](../../together/vm/README.md)). The decisions are [D-376](../../../docs/decisions.md#d-376) and
[D-377](../../../docs/decisions.md#d-377); the known issues are KI-416 and KI-417 in [known-issues.md](../../../docs/known-issues.md).

## What was wrong

Each case was seen first with the code of `dev` at 3ee4245a, by a test that fails there.

| What happens | What the old code did | Test |
|---|---|---|
| The boot menu has 0.1.9 twice from one commit, with and without a kernel parameter, and the person keeps the one that runs | The other one was put first, and the program said "Done" | `tests/test_way_back_approved.py` |
| The boot menu has 0.1.9 twice from one commit, and the two change places between the question and the password (E-737; seen with `dev` at b578cfae, after the first repair) | The old yes was accepted, the other one starts next, and the program said "Done" | the same |
| A package is loaded between the question and the password | Going back dropped it without a word | the same |
| An update is loaded while the next starts are counted | It was dropped; the program said only that the older version could not be put first | the same |
| An update is loaded or still loading, or a package is still being added, behind the password window of `ujust tgos-updates` or its `hold` | Another entry was put first and the update or the package dropped, or the order was changed in the middle of the update | the same, with the real recipe |
| A package waits together with an update that then fails | It was gone, and neither the journal nor the message at the login said so | `tests/test_lost_package.py` |
| A package keeps the PC from starting | The message blamed "the update that was loaded" | the same |
| 0.1.12 refuses 0.1.11 because it is older, and the person goes back to 0.1.8, 0.1.9 or 0.1.10 | There 0.1.11 was removed every day as a version that had failed | `old-programs.py`, below; the form of the file: `tests/test_older_update.py` |
| An older version is offered to a PC with added packages | The journal named a command that rpm-ostree refuses | `tests/test_ask_first.py` |
| The same older version was offered to another version before | The journal named that one as the running version, and no message came | `tests/test_ask_first.py`, `tests/test_older_update.py` |

The ordinary case stands beside them and passes with the old code too: nothing changes meanwhile, no package was added, the version really failed.
26 faults were planted in the changed lines, one at a time. The tests noticed 24; for the other two (a package named at an ordinary start, and a damaged name of the loaded copy on the page) a case was added, and they are noticed now.
A second review planted 52, some of them in its own repairs. 48 were noticed. A case was added for the other four: a third version chosen in the boot menu,
a failed version that is also older, the count of the next starts after a refusal, and the page's last look at the name of the loaded copy.

## The released programs with the new file

```
$ PYTHONPATH=src:tests python3 evidence/fixes/way-back/old-programs.py
v0.1.8, 0.1.11, which 0.1.12 only refused: loaded
v0.1.8, 0.1.13, which failed here: removed again
v0.1.9, 0.1.11, which 0.1.12 only refused: loaded
v0.1.9, 0.1.13, which failed here: removed again
v0.1.10, 0.1.11, which 0.1.12 only refused: loaded
v0.1.10, 0.1.13, which failed here: removed again
$ PYTHONPATH=src:tests python3 evidence/fixes/way-back/old-programs.py 3ee4245a      # the list as `dev` wrote it before
v0.1.8, 0.1.11, which 0.1.12 only refused: removed again
v0.1.8, 0.1.13, which failed here: removed again
v0.1.9, 0.1.11, which 0.1.12 only refused: removed again
v0.1.9, 0.1.13, which failed here: removed again
v0.1.10, 0.1.11, which 0.1.12 only refused: removed again
v0.1.10, 0.1.13, which failed here: removed again
```

The programs are those of the tags, unchanged (0.1.9 and 0.1.10 have the same one). `rpm-ostree` is the stand-in of `tests/test_failed_updates.py`. The versions 0.1.11 to 0.1.13 are made up.

## What was not shown

- The real `ostree admin set-default` with two entries of one commit, and with a loaded update (*later:* shown in a VM, E-736). That one commit can have two entries was seen with the real ostree ([keep-version](../keep-version/README.md)).
- A package that goes with an update that greenboot takes back, on a whole system.
- A kernel parameter that goes with a failed update. It is not named: `rpm-ostree status` does not show kernel parameters.
- The password window for `put-first`. It needs no action of its own: polkit's own question for `pkexec` shows the command, as it did for `ostree`.
- `sudo bootc upgrade`, typed by hand in the same moment. ostree then waits for its lock and uses the place it was given (D-376, consequences).
