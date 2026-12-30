# Working on TGOS

This file is for everyone who works on the project, with or without automated tools. The repository is the only source of truth.
No conversation, chat history or private note is needed, and none is to be trusted over what the repository says. What is not in
the repository counts as not decided and not shown.

**Read next:** [docs/status.md](docs/status.md) (where everything stands), then [docs/roadmap.md](docs/roadmap.md)
(what to do next, with acceptance criteria). The [README](README.md) introduces TGOS to players, and [docs/overview.md](docs/overview.md) to developers and researchers.

## What TGOS is

A research prototype. It is a Linux gaming system built as a bootc image on top of Bazzite, plus Python tools in
`src/tgos`: a TPM attestation agent, a development verifier, a policy engine and a dashboard. Its aim is to meet the
platform requirements that anti-cheat vendors publish, first of all Epic's EAC Linux v2, and to meet them legitimately.
The command `tgos` has the subcommands `status`, `attest`, `session`, `verifier`, `verify-result`, `mode`, `bootentries`,
`games` and `why` (`src/tgos/cli.py`). Its verdict exit codes: `met` 0, `not_met` 1, error 2, `met_on_virtual_tpm` 3, no privilege 4,
unauthenticated result 5.

## Rules that are never broken

1. **Never circumvent, patch out, deceive or disable an anti-cheat. Never fabricate attestation evidence, never
   impersonate Windows, never hide virtualization.** If a goal can only be reached that way, it is not reached; write
   down why. ([DEVELOPMENT.md section 0](DEVELOPMENT.md#0-ground-rules-from-the-project-brief))
2. **Never overclaim.** Every result says whether it was seen on real hardware (PHYSICAL) or in a lab VM (VIRTUAL).
   Nothing is done without linked evidence, and an instruction nobody has tried is marked **[UNTESTED]**. A virtual TPM
   must never give `met`: remotely the TPM's endorsement certificate ensures it, locally only the detection of the VM
   does (docs/known-issues.md, KI-42). The levels are defined in [docs/status.md](docs/status.md#verification-levels).
3. **Keep the security invariants** in [docs/security-invariants.md](docs/security-invariants.md). A change that
   weakens one needs a decision record ([docs/decisions.md](docs/decisions.md)) and a test.
4. **The repository is public.** Never commit personal data: user names, home-directory paths, e-mail addresses,
   serial numbers, MAC addresses, disk ids, a TPM's endorsement certificate, local account names, or details of a private
   setup. (The project's GitHub account name is public: it is part of every installed system's update address.) Search what you are
   about to push: `git log -p --format=fuller origin/dev.. | python3 -I tools/personal-data.py diff`. It names each place, and you decide. It
   cannot know a person's name, and it does not see into pictures ([what else it does not find](docs/build-and-test.md#recording-results)).
   GitHub's push protection catches secrets, not personal data.
   **No links to chats either:** no file, commit message, pull request, comment or release text links to a chat with an AI tool or carries
   its id. Leave out the `Claude-Session:` line, the link below "Generated with" and the link to a project's thread, also where a tool adds
   them by itself; the note that names the tool stays. Nobody but the chat's owner can open such a link, and a commit message cannot be
   changed any more once it is on `dev` or `main`. `python3 -I tools/chatlinks.py files .` finds them in files, and
   `git log --format=%B origin/dev.. | python3 -I tools/chatlinks.py text` in your commits.
5. **The development PC is a private PC in everyday use.** It runs TGOS next to Windows, and games with anti-cheat are played on
   it. Never clear the TPM, never create persistent TPM handles, never cause a TPM lockout (Windows uses the same TPM). Never
   touch the Windows partitions. Never restart the PC, and never close a program that you did not start: only the maintainer
   restarts it, by hand or by starting the restart tests (`HANDOFF-restart-tests.md`). Never run a test that loads a refused
   kernel module (N-08a) except right before a restart: the kernel keeps the module's name in its measurement list until then.
   **Every command there that could hold more than about 200 MB runs through `tools/capped.sh`**, all work together stays within
   8 GB, and nothing heavy starts while a game runs: on 2026-12-22 a script without a limit took 27 GB and froze a game
   ([docs/build-and-test.md](docs/build-and-test.md#commands-on-the-pc-itself), KI-326).
6. **Signing keys, accounts, money and anything sent in the project's name are the maintainer's.** No script and no AI tool reads,
   copies or uses the update-signing keys, types a password, creates an account, buys anything, or files a report with another
   project or a vendor. Two exceptions: the publishing workflow on GitHub, which holds a signing key as a secret, and
   `tools/update-keys.py`, which only the maintainer starts, by hand at a terminal ([docs/update-keys.md](docs/update-keys.md)). Throwaway
   keys, passwords and accounts inside the lab are not meant. **Never delete, rename or replace the secret `TGOS_SIGNING_KEY`** on
   GitHub, and never delete or rename the repository, the account or a published package: PCs with 0.1.6 to 0.1.10 get their updates
   through that key's signature, and GitHub cannot give the key back ([D-363](docs/decisions.md#d-363)). What has to be done by hand is listed in
   [docs/roadmap.md](docs/roadmap.md#what-has-to-be-done-by-hand).

## Where things are

Each fact has one home. Link to it, and do not copy it.

| Question | Home |
|---|---|
| Where does everything stand? What is proven, and how well? | [docs/status.md](docs/status.md) |
| What comes next, and when is it done? | [docs/roadmap.md](docs/roadmap.md) |
| What must hold before version 0.9: the edge cases, with the state of each, the release criteria, and when testing ends | [docs/release-criteria-0.9.md](docs/release-criteria-0.9.md) |
| What is left for version 1.0, because it needs real graphics cards, games, accounts or more PCs | [docs/release-criteria-1.0.md](docs/release-criteria-1.0.md) |
| Which rare and odd situations were found in which TGOS does the wrong thing, worst first, with the state of each | [docs/edge-cases.md](docs/edge-cases.md) |
| What is broken or unsolved? | [docs/known-issues.md](docs/known-issues.md) |
| Why is it built this way? What was rejected (for example Keylime, D-004, and a signed UKI, D-019)? | [docs/decisions.md](docs/decisions.md) |
| What must the code always keep true? | [docs/security-invariants.md](docs/security-invariants.md) |
| How do I build, test, release and record results? | [docs/build-and-test.md](docs/build-and-test.md) |
| How does it work? | [docs/architecture.md](docs/architecture.md), [docs/attestation-protocol.md](docs/attestation-protocol.md), [image/README.md](image/README.md) |
| Risks, and the requirements behind every check | [docs/threat-model.md](docs/threat-model.md), [docs/requirements-matrix.md](docs/requirements-matrix.md) |
| What each anti-cheat asks for, what TGOS gives, what is missing, and which work would move the most titles | [docs/anti-cheat-trust-gap.md](docs/anti-cheat-trust-gap.md) (a summary that links to the homes above) |
| How can a game server tell that the PC which proved itself is the one the player plays on, what must a maker do for it, and what stays possible? | [docs/one-pc-one-player.md](docs/one-pc-one-player.md), with an example of both sides in [examples/player-session](examples/player-session/README.md) |
| Which everyday annoyances of Linux gaming (keyboard pop-up, `gamemoderun`, shader stutter, Wi-Fi lag, ...) are fixed in the image, ranked, with the ones left | [docs/linux-annoyances.md](docs/linux-annoyances.md) |
| Which settings are on by themselves, which stay off, and why (FSR 4, HDR, drivers, everything in Setup Portal) | [docs/tweaks.md](docs/tweaks.md), [every entry](evidence/fixes/tweaks-on-by-default/settings.md), decision [D-553](docs/decisions.md#d-553) |
| How do I measure whether a change makes games faster, smoother or the system quicker to start, and keep the result as evidence? (No tuning change without a measurement.) | [docs/game-performance-measurement.md](docs/game-performance-measurement.md), the tool `bench/gameperf.py`; `bench/screenpace.py` for how evenly the pictures reach the screen |
| Does a window of TGOS answer each press at once, and move without a stop? (Every pull request that changes the image is measured.) | the tool `bench/dashboardperf.py`, [D-490](docs/decisions.md#d-490), [record](evidence/dashboard-and-notices/README.md) |
| Does the interface answer at once and move without a hitch, on the desktop, in console mode and in the dashboard? How that is measured, with limits that fail | [docs/interface-performance.md](docs/interface-performance.md), the tool `bench/uiperf.py` |
| What TGOS looks like: colors, icons, bar, start menu, status panel, and how the look is built, tried and left out | [packaging/look/README.md](packaging/look/README.md), the record [evidence/the-look](evidence/the-look/README.md), decisions D-415 to D-419 |
| How does console mode work, the interface for a television and a controller, what must it never do, and what can only a real PC answer? | [docs/console-mode.md](docs/console-mode.md), its files [packaging/console/README.md](packaging/console/README.md), the record [evidence/console-mode](evidence/console-mode/README.md), decisions D-450 to D-459 and D-605 to D-609 |
| What a right click shows, where, and why | [packaging/look/README.md](packaging/look/README.md#the-menus-of-a-right-click), the record [evidence/right-click-menus](evidence/right-click-menus/README.md), decisions D-580 to D-583 |
| Which drives a person sees in Files and on the desktop, how they get their names, and which ones can be formatted there | [image/README.md](image/README.md), the record [evidence/clear-drives](evidence/clear-drives/README.md), decisions D-590 to D-592 |
| Which programs are there for photos, videos, music, PDF files, sums and the web, how they come into the image, which one opens what, and what is hidden | [packaging/apps/README.md](packaging/apps/README.md), the record [evidence/everyday-programs](evidence/everyday-programs/README.md), decisions D-530 to D-534 |
| Why the image has another Xwayland than the base, which versions of it the build refuses, and what to do when there is a newer one | [packaging/xwayland/README.md](packaging/xwayland/README.md), the record [evidence/fixes/xwayland](evidence/fixes/xwayland/README.md), [D-585](docs/decisions.md#d-585) |
| Why a game closed or another program crashed: where the explanation (`tgos why`, the notice, the page Problems) gets its facts, and how sure each is | [evidence/why-game-quit/README.md](evidence/why-game-quit/README.md), decisions D-255 to D-257; any other program, and launchers that change their logs: [evidence/any-program-crash/README.md](evidence/any-program-crash/README.md), D-405 to D-407 |
| What happened, experiment by experiment | [DEVELOPMENT.md](DEVELOPMENT.md) section 4 (rows E-001 onward), section 5 (milestones) |
| How a user installs, updates and recovers | [docs/install-and-recovery.md](docs/install-and-recovery.md) |
| What a player does when something breaks (the short page) | [docs/when-something-goes-wrong.md](docs/when-something-goes-wrong.md) |
| Which key signs the updates, where it is, how a version is signed, and what to do when a key is lost or stolen | [docs/update-keys.md](docs/update-keys.md) |
| Which reports for other projects (Mesa, Xwayland, the kernel, board makers) are drafted, and what upstream already has | [docs/upstream/README.md](docs/upstream/README.md) (drafts, not filed; only the maintainer files one, rule 6) |
| How to test on real hardware | [docs/physical-validation.md](docs/physical-validation.md) |
| The project's brief | [docs/project-brief.md](docs/project-brief.md) (never edited) |

The repository map is in the [technical overview](docs/overview.md#repository-map). The evidence is in [evidence/](evidence/README.md).

## How work is done here

- **Before you start:** run `git fetch`, then read docs/status.md and the open pull requests. A branch named `wip/...`
  holds unfinished work, and its `HANDOFF-*.md` says what is left. Continue there instead of starting again. `python3 -I tools/base-news.py` says in a
  few seconds whether Bazzite has a newer base than the pinned one; most repairs of the kernel and the desktop come that way.
- **Branches:** a change to the image (`image/`, `src/`, `data/`, `packaging/`) lands on `dev` first. Every push to
  `dev` builds both images on GitHub and publishes them as untested developer builds. `main` gets a new version only
  after a release run in the lab and a tag. Documents, evidence and lab tools about a released version go to `main`
  through a pull request. Details: [docs/build-and-test.md](docs/build-and-test.md).
- **Save early.** A long run can stop without warning. That happened on 2026-12-11 and stopped half of the 0.1.8 work.
  Commit unfinished work to a `wip/` branch and push it before and during long runs.
- **Prove, then claim.** A change counts as done only when someone who did not write it has tried to break it: an independent
  reviewer, or an independent tester who runs it. The project has worked this way since its first review rounds (DEVELOPMENT.md
  section 5, milestone M3). Show that each new test fails on the old code.
- **Record it.** Every experiment gets a row in DEVELOPMENT.md section 4. Since 2026-12-15 several lines of work run in parallel,
  so the numbers of experiments (E-), decisions (D-) and known issues (KI-) come from blocks that are given out centrally, one to
  each line of work. Take the next number of your own block, not the number after the last row. The rows are therefore not always
  in order and may have gaps. E-071 to E-079 are the 0.1.8 work (released on 2026-12-15), and E-070 is reserved for
  the first run of the restart tests on the real PC (`HANDOFF-restart-tests.md`). Without a block, ask for one, and never choose one yourself. Raw output goes under `evidence/`. A choice between alternatives gets a
  record in docs/decisions.md. When a fact about the current state changes, update docs/status.md and search the
  other documents for the old wording. Many of them repeat the current state, and E-069 had to change twelve documents.
- **Tests and checks before every commit:** see [docs/build-and-test.md](docs/build-and-test.md). In short, from the
  repository's root: `PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider tests/ bench/tests/` (pytest from a venv
  outside the lab; the test that failed on the development PC, KI-20, is fixed since 0.1.8). The unit tests take
  under a minute on the development PC and about two in the lab. The link check is
  `python3 -I tools/linkcheck.py . <files>`; it exits with 1 when a link is broken and ends with "0 broken links" when none is.
  `tests/test_linkcheck.py` checks the main documents (README, CONTRIBUTING.md, CLAUDE.md, DEVELOPMENT.md, SECURITY.md, the hand-off files, `docs/` and the
  READMEs of `evidence/` and `image/`) in every run of the unit tests.
- **Root and the lab:** the lab runs as root on the development PC, and only the maintainer starts it there (see docs/status.md).
  Without root you can still read, write code and documents, and run the unit tests.

## Writing style

The documents use plain English with short, concrete sentences, exact names in backticks, and links to the evidence.
They contain no marketing words. Say what was seen, where, and with which version. Say what was not shown, too.

Write in the project's own voice, for a reader who knows nothing about how the work was organized:

- **Use "we" or the passive:** "we measured", "decided on 2026-12-15". Do not write about "the owner", "the project lead" or "the
  user" as a third person. Where a rule needs the role, it is "the maintainer". The PC is "the development PC".
- **Leave out how the work was scheduled:** no agents, sessions, threads, coordinators or usage limits. Write "a second review
  found". [The method](docs/overview.md#method) says once, for all documents, what a review is and that AI tools did most of them.
- **Write American English** ([D-435](docs/decisions.md#d-435)): its spelling ("color", "canceled", "license"), its words ("check a box", "a period", "turn the menu
  around") and its dates ("December 24, 2026"; 2026-12-24 stays as it is). `python3 -I tools/american.py files .` lists what is British, `python3 -I tools/american.py write .`
  changes what it can, and the unit tests run the check. Names in code and file names, quotations, what other programs print and records keep their spelling.
- **Keep what a reader needs to judge a result:** its level, the version, the evidence, and what was not shown. Something that was
  observed without a log stays "reported, not recorded"; it has no level and counts for nothing. A review inside the project is
  not an outside audit. Input driven by software is not a human tester: write "automated input". Where style and rule 2
  disagree, rule 2 wins.
- **Never hide or deny the use of AI tools.** [NOTICE](NOTICE) and the method name it, and so do the `Co-Authored-By:` line of a
  commit and a patch for a project whose rules ask for it. Text by an AI is not sent to a project whose rules forbid it
  ([the rules](docs/upstream/README.md#what-each-project-says-about-ai)).
- **Raw evidence is not rewritten.** Logs, signed files and files with a checksum stay as they are.
- **Write for adults who use computers** ([D-555](docs/decisions.md#d-555)). That holds for every text: the system's own, the README, the guides and the notes of a
  release. Do not explain what an operating system, a program, a terminal, a password or a USB stick is, and do not talk down: no "simply" or "don't worry", no praise
  for pressing a button, no comparison with a guard or a lock where the plain fact says it. Do say what differs from Windows, explain in a few words a term of TGOS,
  Linux or platform security where the reader has to decide something with it, and keep every warning about data loss and every real limit. Short, clear and casual is fine.
- **The [README](README.md) is the front page for players, also ones who have never used Linux.** Short sentences, everyday words, no record numbers. Rule 2
  holds there too: it says once, in plain words, what was seen on a real PC and what only in a virtual one. Detail goes into
  [docs/overview.md](docs/overview.md) and the documents behind it.
- **What a player reads is confident** ([D-390](docs/decisions.md#d-390)). That is every text of the system itself (the dashboard, notices, commands, the installer), the
  README, [the help page](docs/when-something-goes-wrong.md), [the guide](docs/install-and-recovery.md) and the notes of a release. It says what TGOS does and what to do
  next, in the present tense. A limit stands there only when it is definite and the reader would otherwise decide wrongly or believe more than is true: a step that can lose
  data, a game that needs Windows, hardware that does not work, a check that is not met or has no answer, the publisher's last word on who may play. It is said once on a
  page, as a plain fact, without an apology. How a step was tested, how strong a record is and what is still open belong in the records, and the page links to them.
  Rule 2 holds: no claim is stronger than its evidence, no result sounds milder than it is, and an instruction that was tried nowhere, not even in a VM, keeps its
  mark, unless another maker's help page gives the step.
