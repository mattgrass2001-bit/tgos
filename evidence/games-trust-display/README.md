# What publishers say about Secure Boot, a TPM or attestation, shown in `tgos games` and the dashboard (E-108)

2026-12-15, in a cloud container, on `dev` after PR 62 (`f85c8ed`). Verification level: **UNIT**. Nothing here ran on
a real PC or in the lab, and the dashboard's window was not opened (GTK is not available in the container).
Decision: [D-096](../../docs/decisions.md#d-096). Row: `DEVELOPMENT.md` E-108.

## What changed

PR 62 (E-107, [D-095](../../docs/decisions.md#d-095)) recorded, for 11 titles of `data/games/games.yaml`, what their
publisher said about Secure Boot, a TPM or attestation (`trust_signals`). Until now only the generated matrix showed
it. This change shows the same statements where a player looks at their own games:

- **`tgos games`** (`src/tgos/games.py`) prints, under each listed game, one line per statement: which of the three it
  names, its kind ("says Linux lacks it", "requires it on Windows", "requires it on Linux"), who said it and when.
  `--details` adds the words, what the statement means for a TGOS PC, and the source. `--json --all` gives each entry's
  `trust`. Below the games it says that which of the three a statement is about is the list's reading, and that
  `tgos games` reads no measurements: `ujust tgos-status` shows what this PC proves (D-045 is kept: no root, no status
  read).
- **The dashboard** (`src/tgos/dashboard/model.py`, `app.py`) shows the statement and, next to it, what `tgos status`
  measured on this PC for the same things: SB-1 for Secure Boot, TPM-1 for the TPM, MB-1 and MB-2 for attestation, and
  for attestation also whether the verifier configured for TGOS checked this boot. The row is green only when every
  check passes on a PC that VIRT-1 says is physical, measured on this machine as root (the root status helper's current snapshot, or
  `pkexec tgos status`), and, for
  attestation, with a current MET result. A virtual machine, an unknown platform, a status file given on the command
  line, test data or a stale snapshot give at most WARNING, and the text says why.
- Statements change no advice, no status and no verdict. The texts use none of "playable", "supported", "works on"
  or "compatible" (tested for every real entry).

## Files

- [cli-demo.py](cli-demo.py) and [cli-demo-output.txt](cli-demo-output.txt): `tgos games` and `tgos games --details`
  as an ordinary user in Protected Gaming Mode, on a made-up Steam library (Battlefield 6, Apex Legends, Rocket League,
  Counter-Strike 2). Run from the repository's root with `PYTHONPATH=src`.
- [dashboard-demo.py](dashboard-demo.py) and [dashboard-demo-output.txt](dashboard-demo-output.txt): the dashboard's
  rows for Fortnite, Battlefield 6 and VALORANT, built by the view model from the lab's capture of a Protected Gaming
  Mode boot (`tests/fixtures/status-dash-fc45-protected-attested.json`, VIRTUAL), given a timestamp 30 seconds old.
  Every row is WARNING or UNKNOWN there: the capture is of a virtual machine, and its attestation is not current.
  Run with `PYTHONPATH=src python3 evidence/games-trust-display/dashboard-demo.py .`
- [tests-on-old-code.txt](tests-on-old-code.txt): the new tests on `origin/dev` `f85c8ed`: 27 fail, the 137 others
  pass.
- [tests-on-first-draft.txt](tests-on-first-draft.txt): the same tests on the first draft `b6624f6`, before the
  review's findings were fixed: 25 fail, each with the case the review found.
- [review-REPORT.md](review-REPORT.md): the independent review of the first draft (four medium findings, two low),
  and what was done about each.

## Not shown

- Nothing ran on a real PC or in the lab. The dashboard's window was not opened; its test only reads `app.py`'s text.
- No publisher checks a TGOS PC. The rows say what TGOS's own checks found, never what a publisher's verifier would
  decide.
