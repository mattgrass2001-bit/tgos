# The guide's way out for 0.1.8, from the state of E-202: it works (E-203, VIRTUAL, 2026-12-15)

**PASS (20 checks, in the second run; the first, with weaker checks, also passed).** This was tried on a 0.1.8 VM with `cowsay` layered, in the state E-202 reaches: the failed 0.1.9 is the default,
and greenboot gave up. The way out, done as the guide says it: start the previous version from the boot menu, run
`ujust tgos-updates hold`, and restart. After that, the held 0.1.8 ran over three starts (checked by its entry in the boot menu,
`*0.1.8#f02beaea5abb@ghcr.io/…:0.1.8`), greenboot's check passed and set `boot_success=1` each time, and the daily update loaded nothing. The sentence before the 0.1.8 paragraph already said that `hold` drops layered packages (E-202). The paragraph itself did not say
that `hold` asks a second time on such a PC, what to answer, or that the changes must be made again. It says so now.

**Level: VIRTUAL**, one run in the development PC's lab; nothing on a PC.

## How it ran

[e203.sh](e203.sh) ran `lab/rpmostree-shutdown-test.sh --from m6-protected-0.1.8 --guide localhost/tgos:0.1.8` twice. Run 2
([e203.log](e203.log), [vm.txt](vm.txt)) is the one recorded here. Run 1 ([run1/](run1/)) gave the same results, but two of its checks
were too weak; the review found them ([review.md](review.md)), and they were changed before run 2. Both ran from the lab-side clone at `dev` `ca69862` with the script of this branch. Steps 1 to 4 are E-202's
([record](../README.md)). They ended in the state this run is about: greenboot's shutdown unit won the race in the first try, and its
forced way back put 0.1.9 first. 0.1.9 then started four times and failed its check each time (the lab's check log; in run 1
20:52:16 to 20:53:20), and greenboot gave up: "Boot counter exhausted but no rollback trigger set ... manual intervention required", grubenv
`boot_success=0 boot_counter=0`, boot menu `*0.1.9 | 0.1.8`. Those four checks fail by design on 0.1.8, so the run's overall RESULT is FAIL. Step 5 is judged on its own.

Step 5 followed [install-and-recovery.md](../../../../docs/install-and-recovery.md) section 6, "In 0.1.8 and older, which do not have
`back`": "start the previous version from the boot menu (the entries with `ostree:1`), run `ujust tgos-updates hold` in a terminal,
and restart". Two things were done as close to a person as a lab VM allows:
- **The choice in the boot menu.** Nobody sits at the VM's screen. GRUB's `next_entry` named the entry of `ostree:1`
  (`ostree-1.conf`, title "TGOS (Bazzite-based) (ostree:1)") for one start, as `grub2-reboot` does. Then the VM restarted.
- **`hold`.** It ran as root (`sudo ujust tgos-updates hold`), because over ssh pkexec has no window to ask for the password in. Its
  questions were answered "y" from a pipe.

## What it showed

| Step | Seen |
|---|---|
| The boot menu in the stuck state | two BLS entries, "TGOS (Bazzite-based) (ostree:1)" and "... (ostree:0)" (the GRUB menu also has a General mode entry for each, from TGOS's `custom.cfg`): the guide's "the entries with `ostree:1`" names the right ones; the lab took the Protected one |
| Start the previous version from the boot menu | 0.1.8 ran (`0.1.9 \| *0.1.8`: 0.1.9 still the default). greenboot's check passed ("greenboot health-check passed", the lab's check `pass`); greenboot set `boot_success=1` and cleared `boot_counter` |
| `ujust tgos-updates hold` | "You run version 45.20261207-tgos.0.1.8 ... Without hold, the next start would run version 45.20261207-tgos.0.1.9 ... The next restart removes: 45.20261207-tgos.0.1.9 ... Keep 45.20261207-tgos.0.1.8 ...? [y/N] y"; then **"This PC has local changes made with rpm-ostree: cowsay. They are not taken along. Make them again after the restart. Continue? [y/N] y"**; "Updates come from ghcr.io/mattgrass2001-bit/tgos:0.1.8 and must be signed with TGOS's key"; `bootc switch` loaded the published 0.1.8 (`sha256:f02beaea…`); "This PC stays on version 0.1.8 until you run: ujust tgos-updates"; exit 0 |
| The restart | the published 0.1.8 ran, following `ghcr.io/mattgrass2001-bit/tgos:0.1.8`; boot menu `*0.1.8@ghcr.io… \| 0.1.8`: 0.1.9 was removed; `cowsay` was gone ("package cowsay is not installed") |
| Two more restarts | the held 0.1.8 each time (the same first entry of the boot menu), `greenboot-success.target` `active`, grubenv `boot_success=1`; the first start after the hold the same |
| The daily update | on bootc's path now (no local change left): "update_available": false, nothing loaded |
| The end | Protected Gaming Mode, `tgos status` exit 3 (`met_on_virtual_tpm`) |

## What the guide said wrong or not at all

- The 0.1.8 paragraph did not say that `hold` asks a second time on a PC with local rpm-ostree changes, what to answer, or that the
  changes must be made again after the restart. It now says so, in the program's order, for every kind of local change the recipe
  names (packages, overrides and removals, initramfs settings). Making them again was not tried here **[UNTESTED]**. While the PC is
  held it follows the fixed tag of 0.1.8, so the daily update cannot load a listed version, which KI-116 needs. Only once the hold
  ends and packages are layered again is the PC back on rpm-ostree's path, where KI-116 can happen on 0.1.8 (THEORETICAL).
- The sentence that leads 0.1.8 users with local rpm-ostree changes to this way out was hard to follow ("the same shutdown" had
  nothing before it to refer to); it now says what happens. The health-check bullet still said that the note of failed versions
  was "not in a released version yet"; it is in 0.1.8 (E-087), and the bullet now says so and points to this way out.
- The rest was right as written: the entry's name, the order of the steps, and the restart.

## Not shown

- A PC (PHYSICAL), and `pkexec`'s password window in a terminal on the desktop.
- Re-adding the package after the restart.
- The General mode entry of `ostree:1`.
- What the PC does without the choice in the boot menu. With `boot_counter=0`, greenboot's GRUB fragment starts entry 1 once by
  itself (from its source); here the choice in the boot menu and that rule pointed at the same entry.
- The NVIDIA image (`hold` keeps the image the PC runs; read in the recipe).
