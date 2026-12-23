# The keys for updates: off GitHub, off the PC (E-700 to E-703)

The question: can the keys that PCs trust for tested versions leave GitHub and the development PC, and be replaced, without cutting any PC with 0.1.6 to 0.1.10 off from updates? The decision is
[D-360](../../docs/decisions.md#d-360), the guide [docs/update-keys.md](../../docs/update-keys.md).

**Every key here was made for the test and deleted. No key of TGOS was read or used, and nothing was changed on GitHub.**

| What | Level | Result | Output |
|---|---|---|---|
| E-700: the base's own `skopeo` 1.25.1 and `bootc` 1.17.1 judge versions signed with the first keys, the new ones, the developer key, and stolen ones. The rule for each PC comes from `image/build/update-source.py` | UNIT | 38 of 38 as expected | [out/skopeo-and-bootc.txt](out/skopeo-and-bootc.txt), made by [key_changes.py](../edge-cases-1.0/tools/key_changes.py), section "D-360" |
| E-701: GitHub's own scripts against a throw-away registry | UNIT | 70 of 70 facts | [out/github-scripts.txt](out/github-scripts.txt), made by [lab/github-scripts-test.sh](../../lab/github-scripts-test.sh) |
| E-702: a whole TGOS in a VM goes over the change of keys by its daily update, refuses the first key and the developer key afterwards, goes to a developer build and back. The older case "the main key is lost" once more | VIRTUAL | 25 of 25 and 11 of 11 checks | [out/vm-no-key-on-github.txt](out/vm-no-key-on-github.txt), [out/vm-the-main-key-is-lost.txt](out/vm-the-main-key-is-lost.txt), the images in [out/vm-images.txt](out/vm-images.txt), made by [lab/key-cases.py](../../lab/key-cases.py) |

In the VM the letters A to G stand for the keys: A and B are the first two, E and F the new main key and spare, G the developer key. "The journal says why" shows the end of the last two lines of the journal that name a signature; the line after it is the last one, whole.
In this run that check read the journal of the whole start (since E-723 it reads only what this try wrote, and asks for the reason), so for the second refusal in one start ("dev-thief") it could also be met by the first one's lines. What shows this refusal by itself is that its own run of `uupd` failed (exit 1), that nothing was loaded, and that the journal's
last lines are not those of the refusal before. The base's `skopeo` and `bootc` refuse the same signature in E-700.

**The program for the sticks** (`tools/update-keys.py`):

- `tests/test_update_keys.py` tries it with folders in the place of sticks, and a made-up terminal and registry. 33 of 33 faults that were planted in the newer checks were noticed ([out/planted-faults.txt](out/planted-faults.txt), made by
  [tools/planted_faults.py](tools/planted_faults.py)). An earlier round on the first version of the program noticed 33 of 34 (no output kept).
- `make` and `check` ran on a real terminal with the base's Python 3.15.3 and `skopeo` 1.25.1, and with two loop-mounted file systems that were taken away and mounted again ([out/terminal.txt](out/terminal.txt), what was on the screen in
  [out/terminal-screen.txt](out/terminal-screen.txt), made by [tools/terminal.py](tools/terminal.py)). Two things were not as with a real stick: the cloud machine's kernel has no FAT, so they were ext4, and the program was told that a loop device is a stick.
- Its look into an image was run on both real, published images of 0.1.9, reading only and without a login ([out/look-at-0.1.9.txt](out/look-at-0.1.9.txt)). They have exactly the keys and the rule that it expects of a version before the change.

## With one USB stick (E-703)

`make --one-stick` ([D-361](../../docs/decisions.md#d-361)) writes the safe copy into one closed file for a place that is neither the PC nor GitHub. UNIT, with keys made for the test:

- The second half of [out/terminal.txt](out/terminal.txt) and [out/terminal-screen.txt](out/terminal-screen.txt) is a whole run on a real terminal with the base's Python. A folder stood for the cloud drive. The PC's own copy was gone before the file came back. `check` took the
  stick and the file, and refused the file with the other paper.
- `tests/test_update_keys.py` gives the program thirteen files that are not the safe copy of this run: none at all, an empty one, one that is no zip, one of an earlier run, a cut one, a too large one, a packed one, one with other files, four with a wrong list of keys, and one whose spare was
  replaced by the main key and whose list says so. All were refused before the passphrase was asked for. A file whose spare was replaced without that is refused when it is opened. It also shows that `finish` refuses a file that lies on the working stick, that `sign` does not take the file, and that
  the file unpacked onto a stick can be checked and signs.

**Not shown:** a real cloud drive or phone, a real browser, a real stick, the real keys.

## The reviews

**Two independent reviews** read the change of E-700 to E-702, one of them with the real `skopeo` and a throw-away registry. No finding would have cut a PC off or let a false update through by itself. The gravest were in what the person at the terminal does: 12 characters of a digest
were enough to type, and another image with the same 12 can be made in hours; the guide named a source for the digests that a stolen login controls. The others: a file on `dev` could make GitHub's job go green for a version that no PC takes; two partitions
of one stick passed for two sticks; a file name written in an odd way inside an image was not seen; the release run's own test would have stopped at the first version with a developer key. All are repaired, and what cannot be repaired is in the guide,
["What this does not solve"](../../docs/update-keys.md#what-this-does-not-solve).

**Not shown:** a real USB stick; the real keys; a real release that is signed this way; a real PC (PHYSICAL) that takes the change.
