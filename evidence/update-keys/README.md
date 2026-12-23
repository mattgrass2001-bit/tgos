# The keys for updates: off GitHub, off the PC (E-700 to E-702)

The question: can the keys that PCs trust for tested versions leave GitHub and the development PC, and be replaced, without cutting any PC with 0.1.6 to 0.1.10 off from updates? The decision is
[D-360](../../docs/decisions.md#d-360), the guide [docs/update-keys.md](../../docs/update-keys.md).

**Every key here was made for the test and deleted. No key of TGOS was read or used, and nothing was changed on GitHub.**

| What | Level | Result | Output |
|---|---|---|---|
| E-700: the base's own `skopeo` 1.25.1 and `bootc` 1.17.1 judge versions signed with the first keys, the new ones, the developer key, and stolen ones. The rule for each PC comes from `image/build/update-source.py` | UNIT | 38 of 38 as expected | [out/skopeo-and-bootc.txt](out/skopeo-and-bootc.txt), made by [key_changes.py](../edge-cases-1.0/tools/key_changes.py), section "D-360" |
| E-701: GitHub's own scripts against a throw-away registry | UNIT | 64 of 64 facts | [out/github-scripts.txt](out/github-scripts.txt), made by [lab/github-scripts-test.sh](../../lab/github-scripts-test.sh) |
| E-702: a whole TGOS in a VM goes over the change of keys by its daily update | VIRTUAL | running | |

The program for the sticks (`tools/update-keys.py`) is tried in `tests/test_update_keys.py` with folders in the place of sticks and a made-up terminal and registry: 33 of 34 planted faults were noticed, and the last one changes nothing, because the next check
catches the same. `make` and `check` also ran on a real terminal with the base's Python 3.15.3 and `skopeo` 1.25.1, and with two loop-mounted file systems that were taken away and mounted again
([out/terminal.txt](out/terminal.txt), made by [tools/terminal.py](tools/terminal.py); the cloud machine's kernel has no FAT, the usual file system of a stick, so they were ext4). Its look into an image was also run on the real, published 0.1.9
(reading only, without a login): it found the rule and the keys there and refused, rightly, because that image has no rule for a developer key.

**Not shown:** a real USB stick; the real keys; a real release that is signed this way; a real PC (PHYSICAL) that takes the change.
