# Review of caseH.sh before the run

An independent reviewer (Opus) read [caseH.sh](caseH.sh) against D-176, `tgos-failed-updates` and E-273's script; a second
agent (Sonnet) tried to refute each point. All eight points were confirmed and handled before the run:

| # | Point | Done |
|---|---|---|
| 0 | Step 5's expectations had no values per start, and -2 after the first failed check could not tell path A from path B | The header gives the values per start and how to tell the paths apart |
| 1 | Start 1 restarts at once and would leave no record; the lab probe and the journal of the starts before were not read | `early_all` reads each start's probe, greenboot's and `tgos-failed-updates`' lines; S0's shutdown journal is kept |
| 2 | The firmware-page check matched GRUB's own menu entry "UEFI Firmware Settings", and did not run when a start failed | Only OVMF's front page (`UiApp`, "Boot Maintenance Manager") counts, and the check runs whatever `restart` returns |
| 3 | 4b was dropped without saying so | The header says why it is not run; unknown STEPS letters are refused |
| 4 | S0 could be logged as a start, and the "manual" grep could land in another start | S0's boot id is excluded; one ssh call reads the boot id and the grep together |
| 5 | Step 1's expectation was vague about the shutdown | Written out: the line comes once, in S1, and S1's shutdown adds none |
| 6 | Since E-372, step 2's starts restart from the initrd | Added to step 2's expectation |
| 7 | `env1 \| tail -1` dropped the boot id and deployment | Both lines kept |
