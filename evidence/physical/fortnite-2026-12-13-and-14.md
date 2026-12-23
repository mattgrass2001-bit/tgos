# Fortnite on the development PC, 2026-12-13 and 2026-12-14 (E-122)

**Level: PHYSICAL.** Read on 2026-12-15 from the development PC's journal and from Fortnite's own log files, without root,
after the sessions. Nothing was started for this record. The game was played by hand. This record adds what the PC
logged to the [first-hand report](../first-hand-reports/fortnite-2026-12-15.md) and answers most of its open questions (last
section). An independent reviewer checked it against the same logs before Fortnite's status was changed; its corrections
are in.

Files: [game-log-events.txt](fortnite-2026-12-13-and-14/game-log-events.txt) (the events kept from Fortnite's logs, made
with [fntimeline.py](fortnite-2026-12-13-and-14/fntimeline.py), and the replay file names),
[journal.txt](fortnite-2026-12-13-and-14/journal.txt) (the EAC service, the launcher, kernel refusals),
[boot-state.txt](fortnite-2026-12-13-and-14/boot-state.txt) (the protected parameters and TGOS's own checks of the two
starts). Player names, account ids, addresses, host names and the home folder are left out.

## The PC and the system

- The development PC (Intel PTT, Radeon RX 9070 XT), TGOS 0.1.7, kernel `7.3.5-ogc3.1.fc45`, **Protected Gaming Mode**
  in both starts: `tgos.mode=protected` and all protected parameters on the command line, the IOMMU type lock active and
  its self-test refused, the 6 measured sysctls in force
  ([boot-state.txt](fortnite-2026-12-13-and-14/boot-state.txt)).
- TGOS's own check ran once at each start and said `not_met`. For 2026-12-14 the saved result shows why: only PM-2
  failed, because the boot splash `plymouthd` still held `CAP_SYS_RAWIO` at that moment (KI-01, fixed on `dev`), and the
  other 13 counted checks passed. For 2026-12-13 only the verdict line is left, and the hardening unit named the same
  `plymouthd`. The check was not run again, so no verdict from match time exists, and none says `met` for these starts.
- Easy Anti-Cheat's service came onto the PC on 2026-12-13 at 19:32:02 CST, one second before the first session: the
  game's own setup, `EasyAntiCheat_EOS_Setup install prod-fn`, through `pkexec`, as a system extension
  (`/var/lib/extensions/easyanticheat_eos.raw`, `easyanticheat_eos.socket`). The service says "version 0.1.7" (its own
  version, not TGOS's).
- Fortnite is the Windows build, run through Proton from Epic's launcher for Linux (an AppImage). The launcher named the
  runtime `GE-Proton11-14` on 2026-12-14; its lines of 2026-12-13 are not in the journal.

## The sessions

Times in CST (the game logs UTC, six hours later). Each match has its own EAC client session (`LogEOSAntiCheat`
BeginSession before joining the match, EndSession after leaving it, mode 1), and the game's "Anticheat" step completed
before each join. Modes: Battle Royale (`BRRoot`) and Blitz (`BlitzRoot`), from the match server's address.

| When | EAC service | What the game logged |
|---|---|---|
| 2026-12-13 19:32 to 19:33 | 1 min 13 s | the lobby only |
| 2026-12-13 19:33 to 19:49 | 15 min 56 s | **2 Battle Royale matches**: bus at 19:35:35 and 19:43:24; the player was eliminated at 19:41:10 and 19:48:39 and went back to the lobby 43 and 36 s later |
| 2026-12-14 19:02 to 19:18 | 15 min 6 s | the lobby only; ended by the crash of KI-82 (hitches of 1 to 5 s from 19:14, the log stops at 19:18:00, when Xwayland aborted) |
| 2026-12-14 19:18 | 21 s | a start that only reached the lobby |
| 2026-12-14 19:19 to 19:52 | 33 min 3 s | **6 matches**: one Battle Royale (bus 19:25:00, eliminated 19:35:15) and five Blitz. **Two Blitz matches were won:** joined 19:38:34, bus 19:38:49, the server's match state `InProgress` to `WaitingPostMatch` and `EndGame` at 19:42:29, with a winning placement for the local player and the Victory Royale animation, then on to the next match at 19:43:11; and joined 19:44:21, bus 19:44:36, the same at 19:47:52, then on at 19:48:52. In the other three Blitz matches the player was eliminated (19:38:16, 19:44:02, 19:51:21). The launcher logged "Game session ended" after 1,985 s |

Each won match lasted 3 min 55 s and 3 min 32 s from joining to the end (3 min 40 s and 3 min 17 s from the bus): Blitz is
a short mode. The 8 replay files in the game's `Demos` folder match the 8 matches.

In every session that got past the start (all but the 21-second one), Fortnite's own check of the system configuration
said: "Sanction state updated: restriction inactive, 0 requirement(s), blocked from play: no". The Windows build also
logged "Failed to retrieve secure boot information": it cannot read the Secure Boot state through Proton.

## What did not happen

- No line of `LogEOSAntiCheat` in the five game logs reports anything but the start and end of an EAC session and binding
  and unbinding its notifications: no integrity violation was reported. No kick, ban, network or travel failure was
  logged. The EAC service logged only its start, "ProductId prod-fn is already recorded", and "monitored game(s) exited".
- The kernel logged no SELinux denial, no IPE refusal and no lockdown message during the sessions.

## What this shows, and what it does not

- **Shown (PHYSICAL):** Fortnite with Easy Anti-Cheat Linux v2 ran 8 online matches on Epic's servers on a physical TGOS
  0.1.7 PC (the development PC, Radeon RX 9070 XT) in Protected Gaming Mode, each in its own EAC session, with no
  violation and no kick. Two Blitz matches ran from joining to the match's end with a win for the local player. These are
  whole matches in the sense of [D-033](../../docs/decisions.md#d-033), so Fortnite is the first `fully_verified` title.
- **Not shown:** the verdict of `tgos status` at match time (see above); a long Battle Royale match played to its end
  (both Battle Royale matches ended with the player's elimination); what Epic's servers decided about the PC beyond letting
  it play (KI-33); any other PC. The first game session of 2026-12-14, in the lobby only, ended in a crash of the desktop
  (KI-82), not of the anti-cheat.

## The first-hand report, answered

The [first-hand report](../first-hand-reports/fortnite-2026-12-15.md) of 2026-12-15 asked for five things. Now: (1) the version
and mode are known (0.1.7, Protected Gaming Mode), the verdict at match time is not; (2) the launcher (Epic's AppImage),
the runtime (`GE-Proton11-14`, 2026-12-14) and the anti-cheat service's installation are known; (3) the kernel log of the
sessions has no refusal; (4) the anti-cheat service's log and the game's anti-cheat lines are saved; (5) the matches,
their lengths and results are known, with no warning or kick. The report stays as written.
