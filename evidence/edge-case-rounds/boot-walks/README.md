# Random walks through the boot menu

A model of a PC with an `/etc` for every entry of the boot menu: GRUB, greenboot, ostree, the daily update, a clock, a person who picks lines, pins, goes back and adds packages, power that goes away, and versions that work, hang, fail their check or cannot be loaded.
`tgos-failed-updates` in it is the real program: the one of the checkout under test, and in some entries the one of 0.1.10. It was written for the attack on the repair of KI-490 (E-936), apart from the model in `tests/softboot.py`, so that a mistake in one is not in both.

```
bash evidence/edge-case-rounds/boot-walks/run.sh CHECKOUT FIRST_SEED SECONDS
```

It needs Python with the modules of the unit tests and nothing else, runs about six walks a second, writes only into a new folder, and prints the shortest walk for each kind of finding.
**Level: UNIT.** Everything around the program is a model, and a finding is a question, not a proof: each one has to be read.

| Word | What the walk saw |
|---|---|
| `LOST` | the settings that the person used last are in no entry any more, and no page had said so on seven days |
| `LOST-after-0.1.10` | the same after an update by 0.1.10, which has no repair (known, KI-490) |
| `LOST-order-by-hand` | the same after `bootc rollback` by hand |
| `OTHER-FIRST` | another version than the one with these settings starts by itself, and no message told of it |
| `LISTED`, `TOLD-WRONG` | a version that never failed here is on the list of failed ones, or a notice names it |
| `SECOND-ROUND` | a version that never passed its check gets more than its four starts without anybody picking it |
| `NO-UPDATE`, `NO-UPDATE-WHEN-PICKED` | 39 days of doing nothing, or of picking the same line each time, bring no update although one is out that works |
| `GRUB-WAITS` | GRUB cannot load the first line and does not go on to the second |
| `STUCK`, `NEVER-HEALTHY` | twelve starts in a row reach no login although one of the first two lines works |

At ef3448fd (the second version of the repair), 1145 walks in 200 seconds, without the kinds that need 0.1.10: `SECOND-ROUND` 67, `GRUB-WAITS` 45, `LISTED` 13, `NO-UPDATE` 13, `TOLD-WRONG` 10, `OTHER-FIRST` 4, `LOST` 0. At e7ea917a (the first one), 1106 walks: `LOST` 9.
