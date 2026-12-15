# Handoff: the decision records of the everyday-annoyances work (unfinished, E-115 reserved)

**State on 2026-12-15 (paused at the owner's request).** The thread wrote a decision memo with a recommendation for each open question and the coordinator
told it to go with the recommendations as working defaults. Recording them in `docs/decisions.md` was blocked twice by the tool's auto mode, so nothing of
D-090 or D-091 is in the repository yet. This folder holds the sources that were read and the plan. The README here links to `docs/decisions.md#d-090`,
which does not exist until the records are added, so do not merge this folder into `dev` before then.

## The questions and the recommended answers (all of it UNIT at most; nothing ran on a PC)

1. **SELinux module for old Source engine games (missing sound and custom maps): no.** TGOS ships no module, boolean change or helper. Reasons are in [README.md](README.md):
   Bazzite's recipe (`ausearch -c 'hl2_linux' --raw | audit2allow -M ...`) is probably the same grant as the boolean `selinuxuser_execheap` for every program the person starts (an inference);
   the name match can be set by any program; the base already ships one Universal Blue module (`ublue_os_composefs_execmem`, for `kernel_t`); openSUSE rejected the global boolean for the same kind of problem.
   What would change it: a PC run that keeps the `ausearch` and `audit2allow` output and shows a narrower rule, plus the owner wanting these games supported.
2. **Keep the `game-performance` stand-in (D-053): yes**, without a profile hold until a measurement (D-054) shows that a profile changes frame times.
3. **Keep three defaults that give something up: yes.** Wi-Fi power saving off (E-086), `hostname-mode=none` (E-086), the core dump cut at 2 GiB (D-052). If one has to go, drop the core limit (least evidence).
4. **No udev rule for the DualSense touchpad** until a PC check of `ds-inhibit` (KI-77 c).
5. **NVIDIA's `__GL_SHADER_DISK_CACHE_SKIP_CLEANUP` stays unset**; compare on an NVIDIA PC with `bench/gameperf.py stalls` after the first PC run.

## What to do when the owner answers (the decision card in the thread, "Add decisions D-090 and D-091 to the repo's decision records?")

- **Yes:** add `D-090` (question 1) and `D-091` (questions 2 to 5) to `docs/decisions.md` (index rows after D-054, sections before D-080), status "working default; the owner has not answered", numbers from the overflow block D-090 to D-094 (check `origin/dev` for collisions first).
  Add `KI-120` to `docs/known-issues.md` (old Source games may lack sound or custom maps on community servers; TGOS does nothing; the Bazzite module's content was not seen), an `E-115` row in `DEVELOPMENT.md` (UNIT; the sources in this folder), a bullet in `evidence/README.md`,
  and in `docs/linux-annoyances.md` section C the two caveats (probable same grant as the boolean; the name match is not a safe selector), the base's own module, and the openSUSE precedent. Row 8 of the ranking: "Not done, decided: no module (D-090)". One docs-only PR to `dev`, an independent review of the quotations first.
- **No:** delete this folder.

The decision memo, with the reasons and the sources, is a Claude Doc named "Open decisions from the everyday annoyances work".
