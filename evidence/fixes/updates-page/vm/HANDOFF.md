# Case D (the updates page, PR 189) on c0e5c10: run 1 stopped at its own check (2026-12-22)

Run 1 ([run-1-stopped/](run-1-stopped/)) made the lab-only 0.1.9 build of `c0e5c10` (only `src/tgos/__init__.py` changed, never
committed: [run-1-stopped/build/lab019-diff.txt](run-1-stopped/build/lab019-diff.txt); os-release says
`45.20261207-tgos.0.1.9`). It served that build signed at the dev address, and ran `bootc upgrade` for 15 minutes. The
script then looked for "Queued for next boot" in bootc's last three lines. They held only the layer summary
([run-1-stopped/D1-switch.txt](run-1-stopped/D1-switch.txt)), so the script stopped. A fault of the script; nothing about
TGOS was shown. [caseD.sh](caseD.sh) now compares the staged digest from `bootc status` with the served one. Run 2 is
queued after case I in the same night.
