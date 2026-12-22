# Keep-version step 3 again, for SELinux (D-158; VIRTUAL)

Run on 2026-12-22, 09:35–09:54 UTC, before the release thread's note to skip it reached this machine. The same step 3 as
[../README.md](../README.md), from the snapshot `c0e-ready` (`dev` at `c0e5c10`), with [caseE3s.sh](caseE3s.sh): the
package with a lab unit that restarts each start of its deployment before greenboot's check; after GRUB's fallback the
start's SELinux records, unfiltered ([E3-fallback-greenboot.txt](E3-fallback-greenboot.txt)).

- The fallback happened as in run 2: five restarts on the console, then `a4c14c04…` answered, greenboot's green script
  said "… which GRUB started instead of the version that did not start, is the boot menu's first entry now", and the next
  restart started `a4c14c04…` again ([caseE3s.log](caseE3s.log)).
- `getenforce`: Enforcing.
- `ausearch -m avc -ts boot`: `<no matches>`, rc 1. `ausearch -m avc,user_avc -ts boot -i`: `<no matches>`, rc 1.
- The journal of the same start has 19 lines with `avc:  denied`.

So ausearch saw no denial while the journal held 19. ausearch reads auditd's log, and whether auditd ran in this image was
not recorded, so the empty result does not settle D-158's point: the 19 denials' text was not kept (the script counted
them). Not shown: what the 19 denials were, and whether one came from the green script's `ostree admin set-default`. Not
reviewed independently (the night's hard stop came first).
