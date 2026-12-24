# The older version for one start, and the daily update (E-855)

Level: **VIRTUAL**, and UNIT where the text says so. 2026-12-24. A PC in QEMU/KVM with OVMF, Secure Boot and a TPM in software, on GitHub's machines
([how](../../docs/build-and-test.md#the-lab-on-githubs-machines)). No real PC was used. The password, the account and the network were made for the run.

The case: a PC has a newer version, which it uses, and the older one in the second line of the boot menu. In the newer one a person changes the password, makes an account and saves a Wi-Fi network for everybody on the PC. Then they pick the
older version for one start, to look at something, and the daily update runs there. After that the PC is restarted into the newer version.

## What happened ([KI-490](../../docs/known-issues.md))

The update loaded the newest version once more, with the settings of the *older* one, because that one ran. At the restart ostree removed the version that had the changed settings. The old password was back, and the account and the network
were gone. TGOS said nothing about it. With a version that is newer still, that one took the place of the newer version in the same way. The settings were gone already by then, so their loss was not shown a second time.

| Version | Boot menu after the daily update, the running version with a star, a loaded one with a plus | At the next start | File |
|---|---|---|---|
| 0.1.10, as published | `+good`, `good`, `*older` | the first password, no account, no network | [with-0.1.10](with-0.1.10.txt): 10 of 32 checks failed |
| the developer build of the same day, before the repair | `+good`, `good`, `*older` | the same | [with-the-developer-build](with-the-developer-build.txt): 10 of 32 checks failed |
| that build with the repair | `good`, `*older`: nothing was loaded | the changed password, the account and the network | [with-the-repair](with-the-repair.txt): 36 of 36 checks passed |
| the same, on a PC with an added package | the same | the same | [with-the-repair-and-a-package](with-the-repair-and-a-package.txt): @N of @N checks passed |

In the outputs `older`, `good`, `kernel` and `clash` are four versions, from the oldest to the newest. In brackets is what the PC has: the new account's number or `no account`, `network` or `no network`, and the first twelve characters of a checksum of
the password's hash.

It is no fault of ostree, `bootc` or `rpm-ostree`: an update always gets the `/etc` of the running version. The daily update didn't ask which version a person uses otherwise. Bazzite has the same programs and the same daily update, so we expect the same there; we have not tried it.

## The repair ([D-430](../../docs/decisions.md#d-430))

Before the daily update looks for anything, `tgos-failed-updates offered` sees that another version starts next, and that this one was the last that ran without being picked. Then the update waits, and the page Updates says why. The run with
the repair shows the rest of the way too:

1. After the restart the newer version has its settings, and its own daily update brings the next version with them.
2. Picked once more, with a newer version out: the update waits again, and nothing is lost.
3. A person who wants to stay with the older version says so with `ujust tgos-updates back`: the next daily update comes at once.

With an added package the daily update goes through `rpm-ostree` instead of `bootc`. There the same program answers the question, and the run with a package showed the first two steps. In its first try 26 checks passed and one failed, by a mistake of the case: it asked
for the security check in the lab's version `kernel`, whose start files are no release's (K-10). The case asks in `good` now.

Four cases beside it passed with the repair too ([output](neighbors-with-the-repair.txt)): an older version that the update server offers, an older version that is picked while the way back is pending, an update that is taken back and comes again, and one version that is
installed twice.

The rules around it are shown one by one with stand-ins (UNIT, `tests/test_ask_first.py`): the seven days after which updates go on, a version or a kernel parameter that never ran, notes that are damaged or cannot be written, a clock that went
back, and the second look after the update, for when the question had no answer. 69 of the 194 tests there fail with the program of before.

A second review tried to break the first draft and found, among smaller things, three faults that are repaired: the second look removed what a person loaded while the update still ran (`ujust tgos-updates hold`, a package), updates waited for a
kernel parameter with which the PC does not start, and the week was counted from an earlier visit. Each has tests of its own now. A third look at only these repairs found that a PC that is used once a week and always starts the older version
would never have been updated, and that the daily update and the updater app, when both run at once, shared one note of the answer. Both are repaired too.

## What helps with 0.1.10 as the older version

It does not wait, so the update must not come while it runs. The daily update runs once a day, at 4 a.m. or when the PC is switched on later, and all versions on the PC share the note of its last run. So let it run in the newer version first, then pick 0.1.10
and restart before 4 a.m. With 0.1.10 as published the daily update had run by its timer in the newer version, the older one was picked, its timer was due at 4 a.m. and no update ran, and after the restart the password, the account and the network were
there ([the-days-update-first-with-0.1.10](the-days-update-first-with-0.1.10.txt): 12 of 12 checks passed). To have the update come at once, the run set the note of its last run back by two days and took the timer's random delay away in the newer version.
The lab's PC has the timer switched off, so the run switched it on in both versions. The older version was watched for a minute, and its timer named 4 a.m. of the next day. 0.1.8 stays the next start once it was picked
([D-135](../../docs/decisions.md#d-135)), so the guide leaves it out.

## What was not shown

- **A real PC.** The boot menu, the versions and the settings are the real ones of the image; the disk, the firmware and the TPM are QEMU's.
- **A real week.** That updates go on after seven days is shown with a clock that was put forward (UNIT).
- **An update of TGOS's own.** The versions are copies of the tested image with another number, signed with a key of the lab.
- **`ujust tgos-updates back` in the older version on a PC with added packages,** as the end of that case.
- **The older version that has no repair, beside one that has it.** 0.1.10 does not wait, also beside version 0.9.
- **0.1.9 as the older version, a whole evening in the older version, and automatic updates that were switched off in the newer one,** for the guide's steps. They were read in the code.
