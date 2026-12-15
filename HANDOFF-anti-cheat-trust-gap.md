# Hand-off: the anti-cheat trust-gap document (paused 2026-12-15)

Unfinished. Paused by the owner before anything was written. Delete this file in the pull request that adds the document.

## The task

Write `docs/anti-cheat-trust-gap.md`: for each major anti-cheat (EAC Linux v2, EAC under Proton, BattlEye, Riot
Vanguard, EA Javelin, Activision RICOCHET, FACEIT, then a short table for the others), list what platform evidence it
needs, what TGOS gives today with its verification level, and the gap with who owns it. Genuine mechanisms only
(CLAUDE.md rule 1). Mark every statement as vendor (primary), press (secondary), TGOS evidence with its level, or
assumption. End with a ranked list of the engineering work that would move the most titles. Then register the page in
the CLAUDE.md table and the README, run the link check and the personal-data scan, get an independent review, and open
a pull request into `main`.

## Sources already read

Do not copy their facts. Link to their homes: `docs/requirements-matrix.md` sections A to D (rows EAC-*, RIC-*,
BE-*, VAN-*, FCT-*, EA-*, UBI-1, DF-1, MS-1, WIN-*, TGOS-*), `docs/game-compatibility-matrix.md`,
`docs/research-report.md` sections 4.5 and 4.6, `research/R2-ricochet-battleye-others.md` section 8 and its
engineering implications, `research/R3-windows-platform-security-and-maa.md` section 5.2, `docs/vendor-submission.md`
sections 7 and 8, `docs/known-issues.md`, `evidence/sources/epic-eac-linux-v2-beta-2026-12-03.md`,
`evidence/physical/games-2026-12-11.md`.

Titles per anti-cheat in `data/games/games.yaml` (45 titles): EAC 14 (12 satisfied, 2 pending), BattlEye 12 (6
satisfied, 5 pending, 1 not tested), VAC 3, Javelin 3, RICOCHET 3, Vanguard 2, GameGuard 2, XIGNCODE3 2, and one each
for FACEIT, ACE, KSS, NGS, Hyperion, NetEase and Denuvo Anti-Cheat. Two titles use two anti-cheats.

## New since the matrix review (checked 2026-12-15)

- EA's job listing "Sr Manager, Anti-Cheat Engineering" (jobs.ea.com, JobDetail 216759) says: "Help take EA Javelin
  Anticheat to new platforms, including Windows on ARM64 and SteamOS" and "we are exploring SteamOS and other
  platforms". It names no requirements and no date. It is a job listing, not a product commitment. Press: GamingOnLinux
  and TechPowerUp, both 2026-12-07.
- No new public statement found from Epic (after the 2026-12-02 beta post), BattlEye, Riot, Activision or FACEIT.

## Planned ranking (draft)

1. A whole match, and a check at each release on a real PC that Protected Gaming Mode keeps the Proton and native
   anti-cheat paths working (23 titles could become `fully_verified`; roadmap task 5).
2. Keep the EAC Linux v2 conditions true at every start and update: 0.1.8 (KI-01), and KI-08 and KI-25 (roadmap tasks 2
   and 3).
3. More hardware: AMD fTPM, a discrete TPM, AMD-Vi, NVIDIA (KI-36, roadmap task 4).
4. Pin what boots and attest kernel code at run time: reference values (task 6), a verifier that judges IMA's module
   entries (TGOS-IMA-1), a deny-list of vulnerable signed kernels (TGOS-REV-1). This answers the reason Riot gave.
5. A vendor-neutral evidence bundle and a versioned "TGOS baseline" (research-report section 4.6 B), with a measured
   posture event (TGOS-MB-4, task 8), for Javelin, RICOCHET (MAA's TCG and IMA parser) and FACEIT.
6. Firmware and TPM checks before start (TGOS-FW-1, RIC-4, VAN-3).
7. Dual-boot proof that Windows-side FACEIT, Vanguard and RICOCHET still pass on a TGOS PC (TGOS-DUAL-1, FCT-4).
8. A protected game-process policy (TGOS-BPF-1).
9. HVCI-class integrity: no bare-metal path upstream (R3 section 5.2). Write a profile for vendors to accept or refuse.
