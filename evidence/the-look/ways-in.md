# Signing in, the lock and restarting: what was seen where (E-1020, 2026-12-24 and 2026-12-25)

What the pages are and how they are built: [packaging/look](../../packaging/look/README.md). Why, and what they leave out: [D-510 to D-512](../../docs/decisions.md#d-510).

**In short:** WAITS-FOR-RUN-2

## How it was tried

| Where | What runs | Level |
|---|---|---|
| Unit tests, `tests/test_look_signin.py` | the logic of the pages (run in node, with a made-up password check that answers in every order), the scripts and units, every text and its contrast, and whether the build stops on a base that no longer fits | UNIT |
| The build of the image, `packaging/look/check.py pages` | KDE's three real programs load the pages from the finished image, and load KDE's own when ours are gone. A page that does not come stops the build | UNIT |
| A container | KDE's real sign-in, lock and restart programs of the pinned base (Plasma 6.8.4) in a KWin with virtual screens, drawn by the processor: keys, clicks, pictures, a screen reader's events. No systemd, no logind, no accounts service | UNIT |
| The lab cases `the-sign-in-and-the-lock` and `a-sign-in-or-a-lock-that-fails` (`lab/edge-cases.py`) | a VM on one of GitHub's machines with the newest developer build and this branch's files over it: a real start, real accounts, PAM, SELinux, automated input | VIRTUAL |

## The page that is built into the lock can't open a PC (KI-630)

`kscreenlocker` has a page of its own for the case that the desktop's lock page can't be loaded. With the right password it stayed shut in 3 of 3 runs in the container; KDE's ordinary page opened in 3 of 3, with the same program and password.
The built-in page answers inside the signal that asks for the password, and `PamAuthenticator` takes an answer only after it. So a broken lock page would lock a person out. That is why our lock page is a frame that needs nothing but Qt,
and gives way to KDE's ordinary page. The report for KDE is a [draft](../../docs/upstream/kscreenlocker-lost-answer.md).

## The runs in the VM

| Run | State | Case | What it found |
|---|---|---|---|
| [1](https://github.com/mattgrass2001-bit/tgos/actions/runs/51683774686) | `5b76a203` | `the-sign-in-and-the-lock` | 28 of 29 checks passed. The desktop was locked and opened with the first password 20 times of 20. A password that only a German keyboard types, an account without a password, a white picture, two screens and a restart worked, and SELinux refused nothing. The failed check: three wrong passwords were asked about four times. A second press of Enter while the first password was being checked sent it again; the page takes no second one now. The pages for German and Arabic came in English, because the case changed the language without a restart. |
| 1 | `5b76a203` | `a-sign-in-or-a-lock-that-fails` | 18 of 19 checks passed. The right password opened the PC after every fault: our files gone, the lock's program crashed, the sign-in program crashed once and five times, its KWin crashed, a password check that never answers. The failed check: KDE's own page came at the sign-in, but did not say so in the journal. It does now. |

## Two reviews

The first looked at use by keyboard, languages and screen readers (18 findings), and at the build and its tests (12 findings). WAITS-FOR-REVIEW-2

The worst of the first: the restart menu had no mark when it was opened by keyboard, Escape left a half-typed password behind, a white picture made the words hard to read, and the build did not notice when KDE renamed a role or a signal that the pages use.
They are repaired, and each repair has a test. Two things are in the shared module and belong to the look as a whole.

## What is not shown

- **A real PC.** No physical PC has shown these pages: how smooth they are on a graphics card, how they look on a real monitor that was asleep, and a fingerprint reader or smart card are open.
- **The security of the sign-in page was not reviewed independently.** The password check itself is KDE's and PAM's and was not changed. Only the page that takes the password and hands it on is new.
- Accounts from a network directory were only read about, not tried.
