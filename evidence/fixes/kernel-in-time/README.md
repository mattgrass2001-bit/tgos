# A repaired kernel sooner, and a judge that sees an outdated one (E-662, E-663)

2026-12-23, for the version after 0.1.10. Level: UNIT, and the answers of the registry and of kernel.org. No new image was built and no PC was started for this.

[E-660](../kernel-flaws-7.3.9/README.md) found that a program without root can reach 85 published flaws of 0.1.10's kernel with the guards of D-264 (up to 107 on 0.1.10 itself; four fewer with D-341), and that only a newer kernel repairs most of them. So two questions count: how long a repair takes to a TGOS PC, and whether somebody who judges a PC can see that its repairs are missing.

## Where the days go

TGOS starts Bazzite's kernel unchanged. A repair goes from kernel.org to OpenGamingCollective, who make the kernel, to Bazzite's images, to a TGOS version. The days ([days.tsv](days.tsv)):

| Linux | kernel.org | in Bazzite's `stable` | days |
|---|---|---|---|
| 7.3.3 | Nov 6 | Nov 11 | 5 |
| 7.3.4 | Nov 10 | Nov 15 | 5 |
| 7.3.5 | Nov 17 | Nov 23 | 6 |
| 7.3.6 | Nov 23 | Dec 3 | 10 |
| 7.3.7 | Nov 30 | never | - |
| 7.3.8 | Dec 6 | Dec 16 | 10 |
| 7.3.9 | Dec 14 | Dec 17 | 3 |
| 7.3.10 | Dec 19 | not on Dec 23 | - |
| 7.3.11 | Dec 23 | not on Dec 23 | - |

Then comes TGOS's own part. Linux 7.3.6 was in Bazzite's `stable` on December 3 and reached TGOS PCs with 0.1.8 on December 15, 12 days later and 22 after kernel.org. 7.3.9 was in `stable` on December 17. TGOS was put on it on December 22, after somebody had looked, and 0.1.10, which has it, is still in its tests on December 23.

So the way to Bazzite takes 3 to 10 days, and TGOS's own part took 12 the last time. The first is not ours to change. The second is.

## What was built (E-663)

- **A daily look.** `.github/workflows/base-news.yml` runs `tools/base-news.py` each morning. When Bazzite has a newer image than the one `dev` is built on, one issue opens in the repository and stays open until `dev` has it. `tools/base-news.py` also names the newest Linux of the same series now, so a gap at Bazzite is seen too. On this day it said: "the kernel project's newest 7.3 is 7.3.11 of 2026-12-23; TGOS's kernel is 2 versions behind".
- **The change of the base in one step.** `tools/new-base.py VERSION` does everything that needs no person and no VM: the two digests, the lists of boot files and modules, two of the kernel's three tables, the list of missing repairs. Then it prints the lines that compare the bases and sweep the new kernel on GitHub's machines, and what a person has to read.
- **A short way to a release** when only the base changes: [Changing the base](../../../docs/build-and-test.md#a-version-that-only-brings-a-newer-kernel).

**Tried on the last base change.** On the commit before Bazzite 45.20261221 came in, the step made the same `boot-files.json` and `kernel-modules.json` as the work of 2026-12-22, byte for byte, in 7 minutes and 49 seconds ([output](redo.txt)). The two tables were not part of that run; made afterwards by the same function, in 3 seconds, they are the same bytes too. `--records` was not part of it either; that program runs alone in 5 seconds. By hand it had been several steps with a look at the documents between them.

The third table needs a VM for each of the kernel's parameters: for 7.3.9 that was 34 minutes on four of GitHub's machines at the same time ([the run](https://github.com/mattgrass2001-bit/tgos/actions/runs/51089347363), 2026-12-22 from 14:59 to 15:33 UTC).

## What a judge sees (E-662)

Until now nothing in a verdict said how old the kernel is. K-10 says that a kernel belongs to a published TGOS version, and 0.1.8's still does. The new check **K-15** looks the measured kernel up in a list, `data/reference/kernel-fixes.json`: which later versions of Linux repaired published flaws that this kernel has, how many, and since when. `tools/kernel-fixes.py` writes the list from the kernel project's CVE records and the dates of kernel.org.

| Kernel | Published flaws that a finished version repairs since | The first of these repairs came out |
|---|---|---|
| 7.3.5 (0.1.6, 0.1.7) | 2,491 | 2026-11-23 |
| 7.3.6 (0.1.8, 0.1.9) | 1,664 | 2026-11-30 |
| 7.3.9 (0.1.10) | 549 | 2026-12-19 |

So K-15 warns on every TGOS PC today. It is shown and does not count for the verdict ([D-340](../../../docs/decisions.md#d-340)). A game's maker who wants more can say how late a PC may be: `tgos verify-result FILE ... --require-fixes 30` refuses a result when the kernel or GRUB lacks a repair that has been out for more than 30 days, when the verifier's own list of kernel repairs is older than that, or when the kernel is not known. How old the verifier's list for GRUB is, a result does not say.

What it does not say:

- It goes by the version's number. A repair that Bazzite's kernel took in early counts as missing. So does one that only a newer series has: a flaw that is repaired in 7.4 and never in 7.3 stays on the list of every 7.3.
- It does not say that a flaw can be used on this PC. More than one in five are in files that the kernel leaves out, and others are closed.
- It trusts the measurement of the start. A program that has taken over the kernel after an honest start changes nothing in it. K-15 says how much reason there is to fear that, and no more.
- Once a list is older than eight days, K-15 never passes: it warns when the list names a missing repair, and is `unknown` when it names none. A newer Linux with repairs came out every four to eight days since 7.3.3. So a verifier that nobody updates does not call an old kernel good.

## Review

Three independent reviewers read the check, the tools and the texts, and tried them with made-up registries, logs and lists. What they found, and what changed:

- **K-15 passed when GRUB had started another kernel after the listed one.** MB-2 fails on such a start, but `--require-fixes` alone was satisfied. K-15 is `unknown` now as soon as MB-2 does not accept the way of the start.
- **A page of kernel.org that was older than the records emptied a kernel's line without a word,** and an empty line reads as "nothing is missing". The program stops now.
- **An old list passed for 30 days,** although a newer Linux with repairs came out every four to eight days. It is eight days now. `--require-fixes` does not know how old the verifier's list for GRUB is; the texts say so now.
- **The step for a new base wrote `lab/bases.sh` first.** When something failed after that, a second run said that there was nothing to do. It is written last now. What the registry says about an image is checked before it gets into that file, because a shell reads it.
- **`--require-fixes 30` refused a kernel that lacked nothing when the verifier's list was nine days old,** and accepted one that lacked a repair of last week by the same list. The number of days that is given decides now, in both cases.
- The test of the list of boot files had become too kind: it no longer noticed a second entry for a published version. It does again.
- Smaller points: a wrong reason in the everyday text, no day in its warning, a sample in a test that could have come true, the first version of a new series of Linux, one title for two states of the daily look.

Two more read the repairs. They found that some tests would have failed on the next right list or the next published version, because they read the lists that the step changes; they have lists of their own now. The step also left the name of an unpublished version in an entry that a published one shares.
