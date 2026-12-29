# The keys for updates: off GitHub, off the PC (E-700 to E-709)

The question: can the keys that PCs trust for tested versions leave GitHub and the development PC, and be replaced, without cutting any PC with 0.1.6 to 0.1.10 off from updates? The decision is
[D-360](../../docs/decisions.md#d-360), changed in three points by [D-363](../../docs/decisions.md#d-363) (E-706, [below](#new-keys-without-the-first-ones-e-706)), the guide [docs/update-keys.md](../../docs/update-keys.md).

**Up to E-706 every key was made for the test and deleted. No private key of TGOS was read or used for this record, and none of these tests changed anything on GitHub.** The real keys came with E-707, by hand. E-708 and E-709 use their public halves.

| What | Level | Result | Output |
|---|---|---|---|
| E-700: the base's own `skopeo` 1.25.1 and `bootc` 1.17.1 judge versions signed with the first keys, the new ones, the developer key, and stolen ones. The rule for each PC comes from `image/build/update-source.py` | UNIT | 42 of 42 as expected (38 on 2026-12-23, four more with E-704) | [out/skopeo-and-bootc.txt](out/skopeo-and-bootc.txt), made by [key_changes.py](../edge-cases-1.0/tools/key_changes.py), section "D-360" |
| E-701, and with E-706 once more: GitHub's own scripts against a throw-away registry | UNIT | 161 of 161 facts (70 of 70 before E-706) | [out/github-scripts.txt](out/github-scripts.txt), made by [lab/github-scripts-test.sh](../../lab/github-scripts-test.sh) |
| E-702: a whole TGOS in a VM goes over the change of keys by its daily update, refuses the first key and the developer key afterward, goes to a developer build and back. The older case "the main key is lost" once more | VIRTUAL | 25 of 25 and 11 of 11 checks | [out/vm-no-key-on-github.txt](out/vm-no-key-on-github.txt), [out/vm-the-main-key-is-lost.txt](out/vm-the-main-key-is-lost.txt), the images in [out/vm-images.txt](out/vm-images.txt), made by [lab/key-cases.py](../../lab/key-cases.py) |

In the VM the letters A to G stand for the keys: A and B are the first two, E and F the new main key and spare, G the developer key. "The journal says why" shows the end of the last two lines of the journal that name a signature; the line after it is the last one, whole.
In this run that check read the journal of the whole start (since E-723 it reads only what this try wrote, and asks for the reason), so for the second refusal in one start ("dev-thief") it could also be met by the first one's lines. What shows this refusal by itself is that its own run of `uupd` failed (exit 1), that nothing was loaded, and that the journal's
last lines are not those of the refusal before. The base's `skopeo` and `bootc` refuse the same signature in E-700.

**The program for the sticks** (`tools/update-keys.py`):

- `tests/test_update_keys.py` tries it with folders in the place of sticks, and a made-up terminal and registry. 214 of 214 faults that were planted in the newer checks, and since E-706 in GitHub's scripts, are noticed (106 of 106 before E-706, 64 of 64 before E-705) ([out/planted-faults.txt](out/planted-faults.txt), made by
  [tools/planted_faults.py](tools/planted_faults.py)). An earlier round on the first version of the program noticed 33 of 34 (no output kept).
- `make` and `check` ran on a real terminal with the base's Python 3.15.3 and `skopeo` 1.25.1, in a window of 80 columns, and with two loop-mounted file systems that were taken away and mounted again ([out/terminal.txt](out/terminal.txt), what was on the screen in
  [out/terminal-screen.txt](out/terminal-screen.txt), made by [tools/terminal.py](tools/terminal.py)). Two things were not as with a real stick: the cloud machine's kernel has no FAT, so they were ext4, and the program was told that a loop device is a stick.
- Its look into an image was run on both real, published images of 0.1.9, reading only and without a login ([out/look-at-0.1.9.txt](out/look-at-0.1.9.txt)). They have exactly the keys and the rule that it expects of a version before the change.

## With one USB stick (E-703)

`make --one-stick` ([D-361](../../docs/decisions.md#d-361)) writes the safe copy into one closed file for a cloud drive, and `copy` makes a new stick from it. UNIT, with keys made for the test:

- **On a real terminal** with the base's Python: `make --one-stick`, `check` of the stick with a new download, `check` of the file with the other paper (refused), `copy` of the file onto a new working stick with a program that was not on the old one, `check` of that stick, and `copy` of it onto a third. It is the second half of [out/terminal.txt](out/terminal.txt) and
  [out/terminal-screen.txt](out/terminal-screen.txt). A folder stood for the cloud drive; the PC's own copy was gone before the file came back.
- **In the unit tests**, what does not count as the file that came back: none, a copy that stayed on the PC, a download of last time (in `check` and `finish`), one on a stick, a link, an empty one, one that is no zip, one of an earlier run, a cut one, one with one changed bit, one with another page, and one whose spare was
  replaced. All were refused before the passphrase was asked for. Ten ways in which somebody in the cloud drive could change it: with the stick each is seen; without it eight are seen, and two are not (a changed page of text, and a byte behind the end), because nothing on the PC knows the
  file then. A key file that asks for 2 GB of memory is refused.
- A working stick made with `copy` has the main keys only and a new passphrase, and checks, signs and finishes like the lost one. It says that it does not know the file, unless the program ran from the lost stick. `copy` from a stick takes the other stick for the new one, and never says to delete keys on
  the only other one.
- On the second version of the program (commit ada36dd8) 39 of the 116 tests fail. The program before this change does not know the names that the tests use, so they do not start on it.

**Three independent reviews** of the first version, on the code, on what a person at the terminal would do wrong, and on the claims, found 22 points, and a second look at each confirmed them. The gravest: the program called a file good that had never left the PC, or that lay on the one stick; it then said to
delete "the file that came back", which could be the only safe copy; and `finish` took an old download. The file could also carry a program that somebody added. All are repaired but one: the program cannot see where the file was.

**Three more reviews** of the second version found 16 points. The gravest: with only one stick open, `copy` said to delete the keys on it, which is the last copy when the safe one is gone; and the yearly check of the file was content with a download of last year. The others: `copy` put the spare onto the stick
that goes to every release, and named the wrong stick when it copied from one to another; a `copy` that stopped did not say which folder was unfinished; a changed file could be noted as the right one; the last text of `finish` could be read as "delete the new keys"; two runs gave the file one name; nothing
asked for the safe copy between two yearly checks. All are repaired.

**A last review** read the third version (commit 08d3b5ba) and tried it on a terminal emulator. It found no order of steps in which the program deletes the last good copy, no way in which the file alone gives a key away, and 10 points. The gravest: in a window of 80 columns `copy` left most of the typed
passphrase on the screen, because the question and the answer took two lines and one was erased; `check` called a stick "worth nothing" when the project has other keys, which whoever has the GitHub login can cause; and nothing said that a passphrase must not be copied with the mouse, although the desktop keeps
copied text on the disk. The others: `finish` took a folder on a disk of the PC for the second copy, Ctrl and C left half a folder on a new stick, and a day in the future silenced the reminder. All are repaired, and the screen is tried on a real pseudo-terminal in six widths.

**Not shown:** a real cloud drive, a real browser, a real stick, the real keys.

## A way back from the version with the new keys (E-704)

That version refuses 0.1.10, which only the first keys have signed. On a day when it has to be withdrawn, a PC without an older version on its disk can only go forward ([D-362](../../docs/decisions.md#d-362)). With keys made for the test:

- **The base's own programs** (UNIT): a PC with the new version cannot take the older one. A PC with 0.1.10 can. Both take the older content with a higher number and the new keys. These are the four lines of [out/skopeo-and-bootc.txt](out/skopeo-and-bootc.txt) from "version 20 is withdrawn" on.
- **The commands of the guide** (UNIT), run as they stand there by [tools/take_back.py](tools/take_back.py) ([out/take-back.txt](out/take-back.txt)): what goes into the image differs from `v0.1.10` in the number, the keys, D-360's part and the lists of known boot files only. `image/build/update-source.py` of that source builds the rule for both editions into copies of the
  base's files, and `update-keys.py` finds in it what it wants to see before it signs: the new keys and nothing else.
  With made-up boot files for BAD and NEW, and the versions and counts in one test file raised as for every version, all 11,373 unit tests that ran on that source pass (248 were skipped). That is the state of E-706: its first version had left two of them failing, because the scripts come from BAD and one test file from an earlier commit.
- **What trying them found:** the first list of commands gave NEW GitHub's scripts with D-360's part only. The job that moves `stable` then called a function that was not there. It would have gone on without its check whether today's PCs accept the version. The scripts come from BAD now, where they have just published a version.
- **A whole TGOS in a VM** (VIRTUAL, 17 of 17 checks, [out/vm-the-version-is-withdrawn.txt](out/vm-the-version-is-withdrawn.txt), made by [lab/key-cases.py](../../lab/key-cases.py), case 9.15): it goes over the change of keys by its daily update, and its older version is taken off the disk. Then the address for updates gives an older version with the first keys.
  The daily update does not load it, `ujust tgos-updates back` says that there is nothing to go back to, and `sudo bootc upgrade` ends with the error about the signature. Nothing changes on the PC. The daily update then takes a version with a higher number and the new keys, and afterward the PC still refuses a version that only the first key has signed.
  The versions of this test differ in the number and the keys only, not in their content.

**An independent review** found twelve points in the first version. The gravest: nothing brought NEW's entry in the list of tested versions back to `dev`, so the job for the version after it would have stopped; two lists were missing (GRUB, shim), without which a PC that had BAD's newer GRUB would fail a check; and the links on the project's front page would
have gone on offering BAD. The review also corrected this record, which had said that `stable` could not have been moved without the missing function.

**Not shown:** an image of the take-back version, its release run, a PC that goes from 0.9's content to that of 0.1.10, a BAD with a newer Bazzite base, the real keys, and any step on GitHub.

## The source of 0.9.1 (E-708)

The way back from 0.9.0 has to be ready before `stable` moves to it (criterion 9.15). On 2026-12-29 its source was made with the real public keys, from `v0.1.10` and the candidate of 0.9.0. UNIT:

- **A change in between had broken the recipe.** [D-488](../../docs/decisions.md#d-488) made the scripts that publish stricter. The source of 0.9.1 has those scripts, but had D-360's test file and 0.1.10's test against a registry. 42 of 504 unit tests failed, and its release run would have stopped at the registry test. The scripts themselves were right.
  Now `lab/github-scripts-test.sh` comes from the candidate, too, and the test file is D-360's with the later changes about these scripts. Three of its tests are left out, because they read two documents and an update helper that 0.1.10 does not have.
- **After the repair** all 10,871 unit tests that ran on that source pass (247 were skipped), and its test of the publishing scripts against a registry passes with 161 facts ([out/take-back-github-scripts.txt](out/take-back-github-scripts.txt)). [tools/take_back.py](tools/take_back.py) runs the new recipe as it stands in the guide ([out/take-back.txt](out/take-back.txt)).

**Not shown yet:** the images of 0.9.1, its release run, and the way of a PC from 0.9.0 to it.

## The first developer build with the new keys (E-709)

GitHub built commit `9a53e158` of `dev` on 2026-12-29, the first one that ships the new keys, and published it as `g9a53e15` and `latest`. [tools/who_accepts.py](tools/who_accepts.py) then read both published editions from the registry ([out/first-developer-build.txt](out/first-developer-build.txt)). UNIT: the real images and the real public keys, judged by `skopeo` with the rule that a PC has, but no PC loaded them for this record.

- **Each edition has two signatures.** The first main key accepts it, so a PC with 0.1.10, or with an older developer build, can take it. The new developer key accepts it, too. So the secret `TGOS_DEV_SIGNING_KEY` holds the key that `make` wrote there.
- **Nothing else accepts it:** the first spare key, the new main key, the new spare key and a key that was made for this check refuse it.
- **What it ships** are the three new public keys. Its rule wants `main` or `spare` for tested versions, and takes the developer key only for the two developer addresses.

**Not shown:** the crossing of a PC to this build and a tested version with the new keys.

## Five edge cases in the program (E-705)

A round of reading for edge cases found five in `tools/update-keys.py`. Each is repaired and has a test (UNIT, with keys made for the test):

- **The window is closed at the last question of `make`.** The program ended at once. The file with the public halves was there, and the private half of the developer key was lost. Now a closed window and a shutdown end it like Ctrl and C, a second signal does not stop the tidying up, and the file gets its name only when GitHub has the key.
  On the way by hand, Enter counts only when `gh` sees a new secret. When `gh` cannot tell, the program asks for a look at the page.
- **A second `make`** replaced the developer key on GitHub without a question when the first one's file had been moved away. Now it stops when the project has new keys, and asks when GitHub has a key for developer builds, or when that cannot be seen.
- **A new stick made by `copy`** does not know what the lost one has signed. So `sign` now also reads the signatures that the project has, at the tag, on `dev` and on `main`, and stops when they are for other images of that version.
- **A stick that turns read-only while it is written** was called empty, with closed keys on it. Now the program says which stick has to be destroyed, which paper to tear up and which to keep. A stick that was only pulled out is plugged in again. More on this below.
- **A stick with Btrfs, or an encrypted one,** was left out without a word. It is named now.

An independent review of the first version of these repairs found nine points. The gravest: after a `copy` that failed on the new stick the program said to tear up "the papers of this run", which could be read as the paper of the only copy that is left; and on the way by hand Enter was still enough when `gh` could not answer. All are repaired.

**A second review tried it with a stick that is pulled out** (VIRTUAL) and found that the first repair of the read-only stick was not enough. We then tried ten such moments with the base's kernel 7.3.9, on FAT and on exFAT. A USB stick of QEMU is unplugged or refuses to be written while the program writes it, or its file system is made read-only by the test. Then it
is plugged in again ([out/pulled-out.txt](out/pulled-out.txt), made by [tools/pulled_out.py](tools/pulled_out.py)). Text stood for the keys. Wrong means: the program says something milder than what is on the stick, or a file that it has written is not there.

| | FAT | exFAT |
|---|---|---|
| the program before E-705 | 7 of 10 wrong | 6 of 10 wrong |
| after E-705 | 10 of 10 right | 10 of 10 right |
| after E-706, for a stick from `copy` and for one from `make` | 10 of 10 right, each | 10 of 10 right, each |

- **"Nothing is left on it"** was said about a stick with closed keys on it, when it was pulled out, read-only or broken. The stick itself cannot be asked: on FAT the folder of a stick that is gone can look empty, and a deletion can seem to work without the stick. So the program goes by the files that it began, and asks the kernel whether the stick is there. The keys are
  written after the other files, and the list of them last.
- **After Ctrl and C** the closed keys were still on an exFAT stick that was pulled out at once, and nothing said so. Now the deletion is written to the stick before the program ends. A second Ctrl and C does not stop that.
- **When everything was written and the stick was pulled out without Safely Remove,** four of the five files on FAT had 0 bytes, and the last one still had its earlier name. `make` reads the stick again before it goes on, so it would not have called that stick good. A new file is written, flushed with `fsync` and then renamed. After that, one more `fsync` of the file and of its folder is
  not enough on FAT: the last file kept its earlier name. `syncfs`, which writes out the whole file system, was enough. The list of what the stick has signed had the same fault.
- **A stick that comes back without what was written** was waited for, for half an hour and without a word. Now the program says at once that a stick is open and that the folder is not on it (UNIT).

**A third review** read these repairs, as a programmer and as the person at the terminal, and a second look confirmed 13 points. The gravest: after a `copy` that failed, the sentence "plug it in again and delete that folder" followed the one about the stick that is to be kept, which can be the last copy. Now each sentence that says delete or destroy names the NEW stick. The others: Ctrl and C while a
stick was tidied up ended the program without a word about the keys on it; a `make` that stopped at its first stick did not mention the papers; an error of the PC's disk after the last step threw a finished `make` away. All are repaired.

On the real terminal `make`, `make --one-stick`, `check` and `copy` ended well again, with the question before the second `make` replaces the key.

**Not shown:** a real stick that is pulled out or turns read-only, a real stick with Btrfs or encryption, a real shutdown, and the real keys.

## New keys without the first ones (E-706)

Up to E-705, `make` asked for the folder of the first keys, copied them onto each new stick, and `finish` later deleted the main one from GitHub. [D-363](../../docs/decisions.md#d-363) ends that: `make` needs no earlier key, GitHub's job makes the signature for PCs with 0.1.6 to 0.1.10, and nothing of the project deletes the secret.
With keys made for the test:

- **The program** (UNIT): `make`, `make --one-stick`, `check` and `copy` ended well on a real terminal with the base's Python ([out/terminal.txt](out/terminal.txt), [out/terminal-screen.txt](out/terminal-screen.txt)). The working stick has `main`, the safe copy `main` and `spare`. `make` stops when GitHub does not have the first key. At its end it looks again: it says so when that key is gone or another one, and asks for
  a look at the page when GitHub does not answer. `sign` writes into its file for which versions GitHub has to sign along. A version that still ships the first keys is left to GitHub alone.
- **GitHub's scripts** (UNIT, [out/github-scripts.txt](out/github-scripts.txt)), with the base's `skopeo` against a registry on the same machine: a version that is signed by hand with the new key and by the secret is accepted by a PC of every version. With another key in the secret the job fails, names the PCs that would refuse it, and nothing has the version's number then. The secret alone cannot publish a version with the new keys.
  A developer build is signed by both keys. With another key, or other text, in the place of the first one, the job stops before `latest` moves, and a PC with the old keys keeps its way across. Once a tested version has the new keys, it goes on and warns. That the job also stops without the secret is shown by the unit tests only.
  `stable` goes from the old keys to a version that only the new ones have signed when the file with the signatures names the PCs that are left behind. Without that it stays.
- **No way to delete the secret** (UNIT): a test looks through the programs, scripts, workflows and documents for a command that deletes or sets it, or that deletes or renames the repository, and for the addresses at GitHub that do the same.
- **Answers at random** (UNIT, [out/random-answers.txt](out/random-answers.txt), made by [tools/random_answers.py](tools/random_answers.py)): 10,000 runs of `make`, three of four with `--one-stick`, with wrong, early, empty and repeated answers, passphrases of old papers, a key file that breaks on the stick, a `gh` that does not answer, Ctrl and C, Ctrl and D.
  6,124 said "Done". In all of them both copies opened with their papers and held the published keys. In 19 of them GitHub has no developer key, because a wrong "yes" said that it has one; the job for developer builds then stops before `latest` moves. The other runs left no `update-keys.json` behind. In a copy of the program that does not read the stick back, 23 of 400 runs were found out, and in one that sends another
  developer key to GitHub 243 of 400.
- **The sticks** (VIRTUAL): the ten moments of E-705 again, now for a stick from `copy`, whose keys PCs trust, and for one from `make`, whose keys are new and worth nothing when it stops ([out/pulled-out.txt](out/pulled-out.txt)).
- **What a PC does when the first key is lost** (VIRTUAL, 13 of 13 and 12 of 12 checks, [out/vm-the-first-key-is-lost.txt](out/vm-the-first-key-is-lost.txt), made by [lab/key-cases.py](../../lab/key-cases.py), case 9.16; the scripts and the program are those of commit 7349b777): a whole TGOS that knows only the first keys refuses a version that only the new key has signed, says why, and stays as it is. By hand it goes to the version that brought the new keys, by its number, and from
  there to `stable`. In the second case no tested version was ever signed with the first key: it refuses the newest developer build, which has the developer key's signature alone, goes to the one that both keys have signed, by its own number, and from there to the tested version with `ujust tgos-updates`. After each way it trusts the new keys only, and it refuses a newer version that the first key has signed.

**Four independent reviews** read the first version (commit 39944940): one on its security, which found the program good as it was and eight points around it, and three on the code, on what a person at the terminal would do wrong, and on the claims. Those three found 35 points, and a second look confirmed each. The gravest:

- The way across over the first developer build would have closed with the next push to `dev`. After a loss, or with another key in its place, the job only warned and moved `latest` to a build that PCs with 0.1.10 refuse. The test for a whole TGOS did not see that, because it served the good build as `latest`. Now the job stops until a tested version has the new keys, and the way uses the build's own number, which stays.
- After a loss, `stable` could never have moved from 0.1.10 to a version that only the new keys have signed: its job stopped whatever the file with the signatures said.
- The guide's commands for the way back gave a version with two failing unit tests, so its release run would have stopped.
- Commands that the program and the guide show did not work for a stick whose name has a space, such as USB DRIVE. `sign` said to take the stick out, one line after asking for a check that needs it. A passphrase that was typed too early stayed on the screen. `check` did not compare the file with a stick that `copy` had made. Two runs on one day gave papers that looked the same.

All are repaired, and each repair of the program and of the scripts has a test that fails on the version before. A second security review read the repaired version and found it good; the runs with random answers come from it.

**An attack on that version** (E-947, commit 7349b777) tried 80 orders of slips, losses and faults, by the program at a terminal, by GitHub's scripts with a registry on the same machine, and by the guide. No order loses a key that PCs need today, and none lets a false update through. 28 points came out of it, one of them serious:

- **Making the keys a second time.** The program and the guide allowed it "when no version with those keys is out". A developer build brings the keys first, some hours after `make`. If both copies are lost then, a second `make` would have replaced `TGOS_DEV_SIGNING_KEY`, the last key that signs for PCs on that build. Now both texts name the developer build, and `make` reads the newest one and stops when it has a key of its own.
- One short error of the registry was reported as "somebody has replaced GitHub's first key", with the real reason thrown away. A developer key that was pasted wrongly by hand stopped the developer builds, and every text forbade the way out. The players' guide sent PCs on developer builds back with a command that is refused until a version with the new keys is `stable`.
- At the terminal: a passphrase that was pasted passed for one that is on paper, an Enter too many ended a nearly finished `make`, two `make` at the same time took each other's file away, and on a desktop in French or Spanish the download was looked for in the wrong folder. The stick got the program file that lay there minutes later, and nothing compared it.
- Nothing on a stick said whether its `make` got to its end. Now `make` puts `update-keys.json` on each stick at its end, and `check` looks for it.

25 are repaired. Three are written down only. When the stick is full or is pulled out while it is written, `make` still ends, and the papers have to be written again. When GitHub's first key is lost before `make`, the program stops, and needs an addition first. After a second developer key, PCs on earlier developer builds need two commands by hand, and the job does not say so ([KI-400](../../docs/known-issues.md)).

**A second attack** went at these repairs and found 32 smaller points, none that loses a key, reveals one or stops an update. Two changed this work: the guide had the first copies deleted before `make` has looked whether PCs trust them, and two new tests failed in the tree of the way back.
The slips at the terminal among the others are [KI-402](../../docs/known-issues.md). Another review of the finished program (SHA-256 `7f8fca76c15df248e132af57b6f0d5a3a56ec0ebd831f08a670a2b40ec614fce`) found nothing of that kind either, with 4,500 more runs of random answers.

**Not shown:** GitHub's real job with both signatures, the real secret, a real stick, a real cloud drive, the real keys.

## The reviews

**Two independent reviews** read the change of E-700 to E-702, one of them with the real `skopeo` and a throw-away registry. No finding would have cut a PC off or let a false update through by itself. The gravest were in what the person at the terminal does: 12 characters of a digest
were enough to type, and another image with the same 12 can be made in hours; the guide named a source for the digests that a stolen login controls. The others: a file on `dev` could make GitHub's job go green for a version that no PC takes; two partitions
of one stick passed for two sticks; a file name written in an odd way inside an image was not seen; the release run's own test would have stopped at the first version with a developer key. All are repaired, and what cannot be repaired is in the guide,
["What this does not solve"](../../docs/update-keys.md#what-this-does-not-solve).

**Not shown:** a real USB stick; the real keys; a real release that is signed this way; a real PC (PHYSICAL) that takes the change.
