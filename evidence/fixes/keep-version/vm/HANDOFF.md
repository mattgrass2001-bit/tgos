# Case E (keep-version, PR 207) on c0e5c10: run 1 stopped for another thread's GPU slot (06:39 UTC, 2026-12-22)

Run 1 is to be run again from the start (`SHA=c0e5c108… SNAP=c0e-ready caseE.sh`). Its records so far are in
[run-1-stopped/](run-1-stopped/). What they show already (VIRTUAL, not yet reviewed):

- E1 and E2 ended ([run-1-stopped/caseE.log](run-1-stopped/caseE.log)).
- E3: four starts with the package stopped by the lab unit (6–7 s each, boots -4 to -1 in
  [run-1-stopped/E3-stopped-facts.txt](run-1-stopped/E3-stopped-facts.txt)). Then GRUB started the version without the
  package (`a4c14c04…`), and `ostree admin status` lists it first (the default).
- greenboot-healthcheck in that start: "… which GRUB started instead of the version that did not start, is the boot menu's
  first entry now" ([run-1-stopped/E3-fallback-start.txt](run-1-stopped/E3-fallback-start.txt)). No SELinux denial matched.
- The script did not see this. Its `dep()` follows the start's `ostree=` link, and after `set-default` that link names
  the other deployment (`d3d16e89…`). So it waited for the older commit until it was stopped. `dep()` must read the
  booted deployment from `ostree admin status` (the `*` line) before the rerun.
