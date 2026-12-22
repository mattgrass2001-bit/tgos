# Keep-version step 3 again, for SELinux (D-158; VIRTUAL)

**Correction (2026-12-22, later the same day).** `ausearch` reads its standard input, not auditd's log, when that input is not a
terminal, unless it gets `--input-logs`. This run called it through ssh from a script, so its two `<no matches>` below say
nothing about auditd's log. What the run does show: SELinux was enforcing, TGOS's step changed the order all the same, and
none of the 19 denials in the journal names `ostree`. Whether auditd's log had a denial of that step is not shown. The
text below is left as it was written; where it says that auditd's log held no AVC record, it is wrong.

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

So ausearch saw no denial while the journal held 19. The 19 denials' text was not kept (the script counted them).

## Records review (release thread, 2026-12-22)

The lab's first reading said that whether auditd ran was not recorded, and that a denial of the green script's
`ostree admin set-default` could be among the 19. Both are answered by files of this run:

- auditd ran. [E3-console.txt](E3-console.txt) has "Started auditd.service" in every start; in the start after the fallback
  at line 1578, and greenboot's check starts at line 1692. So both `ausearch` calls read the log of a running auditd, and it
  held no AVC record from the start on.
- The script also searched the journal's denials for `ostree` (the section "AVC denials naming ostree" in
  [E3-fallback-greenboot.txt](E3-fallback-greenboot.txt)). It printed nothing: none of the 19 names `ostree`.
- The order was changed under Enforcing: the green script said "is the boot menu's first entry now", and the next restart
  started `a4c14c04…` again ([caseE3s.log](caseE3s.log)).

So D-158's SELinux point is shown in a VM (VIRTUAL): SELinux enforced and recorded no denial of the green script's step.
Not shown: what the 19 denials in the journal were. A record that reaches auditd also reaches the journal, so they most
likely came before auditd started; that is our reading, not something this run recorded. Next time, keep
`journalctl -b -k --grep "avc:  denied"` whole.
