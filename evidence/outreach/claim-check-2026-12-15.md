# Claim check of the vendor briefs, 2026-12-15

An independent checker (an AI agent that did not write the briefs) compared every claim in `docs/outreach/` and the edits to
`docs/vendor-submission.md` and `docs/anti-cheat-trust-gap.md` with the repository's records, before the drafts were
committed. Its report follows unchanged, then what was changed for each finding.

## What was changed

| Finding | Change |
|---|---|
| 1 | BattlEye brief: the Fortnite row says it was the EAC path, not BattlEye; two whole matches, both short Blitz; TGOS's verdict at match time not recorded. The Epic and generic briefs say "short Blitz" too. |
| 2, 3 | All three briefs: the E-064 row says "at the PC's first start (2026-12-10)", "one start", and that the check during that start said `not_met`. The BattlEye and generic briefs list KI-01 (9 of 9 starts; only the first start was checked again after the login). |
| 4 | BattlEye brief: "two of them critical", and what KI-47 is. |
| 5 | Generic brief, "In short": `met` only at the first start, after the login, the verifier on the same PC, the start-time `not_met`, 8 matches with two short whole ones. |
| 6 | All three briefs: General mode has been started in lab VMs only. |
| 7 | All three briefs: AMD's IOMMU never ran on real hardware (KI-36). The generic table says "Intel only" for the IOMMU row. |
| 8 | BattlEye and generic briefs: out-of-tree modules signed by Universal Blue; in-tree modules carry the kernel's own build key. "Only well-known keys for the boot chain's signatures". |
| 9 | Generic brief: the TPM and BIOS facts are in 0.1.8, not released; Intel PTT's TPM-Fail is not detected; KI-71, KI-72. |
| 10 | BattlEye brief: the press reports are named (Rust and FOR HONOR, two EAC titles), and for the BattlEye titles our sources give no stated reason. |
| 11 | Epic and generic briefs: the update row says what E-057 shows (remote attestation after the update, the rollback and the roll-forward) and cites `vendor-submission.md` §3, which says the update came from the lab's registry and key. |
| 12 | `vendor-submission.md` §9, `docs/status.md` (Fortnite row) and E-122: "the check during both starts said `not_met`; the saved result of 2026-12-14 shows PM-2 as the only failure". |
| 13 | Epic and generic briefs: the update-signing keys (KI-13, KI-14). Epic brief: faults outside the checks, with KI-82. KI-80 is not named in the briefs. |
| 14 | No change (the checker found it fine). |
| 15 | Generic brief, the Windows-requirements table: "one PC" on every PHYSICAL row. |

## The checker's report

# Fact check: docs/outreach/* and the three small edits (2026-12-15)

**Verdict: needs_fixes.** No privacy problem, no broken link (linkcheck: "0 broken links"), nothing in "What we ask" that weakens or skips a check. But three briefs leave out facts that a reader needs to size the Fortnite and `met` results, and the BattlEye and generic briefs leave out KI-01 altogether.

## Findings

1. **battleye.md:42 (Fortnite row), major, understated.** Quote: "Fortnite ran 8 online matches ... with no violation and no kick | PHYSICAL, one PC". Source: fortnite-2026-12-13-and-14.md ("What this shows"): only 2 of 8 were whole, both Blitz (3 min 55 s, 3 min 32 s); both Battle Royale matches ended with the player's elimination; TGOS's verdict at match time not recorded. epic-eac.md:92 and generic.md:122 carry the "two whole matches" part, but battleye.md does not. The brief also puts a Fortnite row into a BattlEye brief, so a reader may take it as BattlEye evidence. Rewrite: "Fortnite ran 8 online matches through its EAC Linux v2 path (not BattlEye) ...; two, in the short Blitz mode, were played from joining to the end; TGOS's own verdict at match time was not recorded".

2. **battleye.md:53-54 and generic.md:147-149 (faults), major, understated.** Neither mentions KI-01: TGOS's start-time check says `not_met` at every start of the real PC (9 of 9; known-issues.md:14, status.md "Capabilities"). Yet both claim "all 14 counted checks `met`" (battleye.md:41, generic.md:123) without "after the login, first start only". Only epic-eac.md:92,103-105 is careful. Add to both: "At every start of the real PC TGOS's own start-time check said `not_met` (KI-01, PM-2, boot splash); `met` was seen after the login, at the first start only (E-064). The fix is in 0.1.8, unreleased."

3. **epic-eac.md:93, battleye.md:41, generic.md:123 (E-064 row), minor-major, understated.** "All 14 counted checks `met`" was seen after the login of the first start (2026-12-10); the Fortnite starts (12-13, 12-14) were different starts, and only the first start was re-checked (status.md "Starts so far"). epic-eac.md says "after the login" but not "first start only". Add "at the first start only, not at the Fortnite starts".

4. **battleye.md:53 vs epic-eac.md:113 and generic.md:148, minor, understated.** battleye.md: "one critical (KI-47) and 19 found by an audit". Two of the 19 are critical (status.md "A critical fault"; KI-60). Rewrite: "one critical (KI-47) and 19 found by an audit, two of them critical (KI-60 to KI-69)".

5. **generic.md:82-83, major, overclaim by omission.** "On one physical PC it does, as judged by TGOS's own verifier, and Fortnite ... has run whole online matches on it." It leaves out that the start-time verdict was `not_met`, that only 2 matches were whole and short (Blitz), and that the verifier ran on the same PC. Rewrite: "On one physical PC, TGOS's own check said `met` after the login (verifier on the same PC) and Fortnite ran 8 online matches in Protected Gaming Mode, two of them to the match's end (a short mode); the start-time check said `not_met` (KI-01)."

6. **epic-eac.md:68-70, battleye.md:22-23, generic.md:92-93 (General mode), minor, understated.** "General (developer) mode ... boots the same signed system without them, and PCR 8 tells the two apart." General mode and switching are VIRTUAL only and have never started on a real PC (status.md "Capabilities" and "Real hardware" step 5). Add "(VIRTUAL; never started on the real PC)".

7. **epic-eac.md:63-64, battleye.md:21, generic.md:90-91 (IOMMU on "on Intel and AMD"), minor, understated.** AMD-Vi never ran on real hardware; IO-1's failure case is VIRTUAL only (status.md checks table). Add "(AMD never run on real hardware, KI-36)". Same sentence in battleye.md and generic.md omits "Intel and AMD" but the same limit applies.

8. **battleye.md:19-20, 25; generic.md:89-90 ("modules signed by Universal Blue"; "only well-known keys in the boot chain"), minor, overclaim.** vendor-submission.md §2 table: in-tree modules are signed by the kernel's build key, "not on a list; trusted because the signed kernel contains it". Only epic-eac.md:60-61 says "out-of-tree modules". Rewrite: "the kernel and its out-of-tree modules signed by Universal Blue (in-tree modules by the kernel's own build key)".

9. **generic.md:97-99 (faulty TPM/BIOS lists), minor, understated.** The lists exist only on `dev` (0.1.8, unreleased), UNIT (E-102, E-103; status.md). The brief gives UNIT but presents them as what "TGOS does by design" of the product. Add "on `dev`, not in the released 0.1.7". Also KI-71: TPM-Fail on Intel PTT is not detected.

10. **battleye.md:12-14, minor, unsupported as worded.** "Publishers have named cheating from Linux as a reason not to enable their titles (press reports)". anti-cheat-trust-gap.md:60 and :141 support this for Rust and FOR HONOR (EAC titles). The five pending BattlEye titles' entries in the game matrix (Destiny 2, Tarkov, GTA, Marathon, R6) give no such stated reason; Marathon says Bungie "has not answered". Rewrite: "Some publishers (for example Facepunch for Rust and Ubisoft for FOR HONOR, both EAC titles) have named cheating on Linux as a reason (press reports)".

11. **epic-eac.md:97, generic.md:126 ("the lab's registry and update key"), minor, no source for the parenthesis.** E-057 / summary.txt show update, rollback, and (separately, ISO install) `met_on_virtual_tpm` locally and remotely, but no source says the registry and key were the lab's; status.md says some VIRTUAL runs used GitHub's real registry. Either cite the log or drop the parenthesis. Also summary.txt lists update and ISO install as separate steps: "also after a signed update" is not shown as a verdict after the update. Rewrite: "The 0.1.7 image gives `met_on_virtual_tpm` locally and remotely (ISO install); the signed update, rollback and roll-forward passed in the same run (E-057)".

12. **Fortnite starts, "PM-2 only" at both starts: vendor-submission.md:442 (edit) , minor-major, overclaim.** "at both starts the start-time check said `not_met` for PM-2 only". The record (fortnite-...md "The PC and the system") has PM-2 as the only failure for 2026-12-14 only; for 12-13 "only the verdict line is left, and the hardening unit named the same `plymouthd`". Same slip in status.md ("at each start only PM-2 failed"), E-122, and anti-cheat-trust-gap.md (not in the diff). epic-eac.md:103-105 is right. Rewrite: "(on 2026-12-14 the saved result shows only PM-2 failing; for 2026-12-13 only the `not_met` line survives, KI-01)".

13. **Faults of the released version a vendor should know, minor, left out from all four briefs.** KI-80 (the screen did not come back in 2 of 10 starts; amdgpu/ATPX), KI-82 (a desktop crash during a Fortnite session; the epic brief does not say the first session of 12-14 ended that way, though the record does), KI-13/KI-14 (both update-signing keys on the development PC; the main key is a GitHub secret). epic-eac.md:61-62 says the keys "sign update images only and are not in the boot chain", true, but a vendor reading "update" should hear KI-13/14. Suggest one line in "What is not shown": "Both update-signing keys are on the development PC and one is a GitHub secret (KI-13, KI-14). One game session ended in a desktop crash (KI-82), and 2 of 10 starts lost the screen (KI-80)."

14. **epic-eac.md:101, minor, wording.** "Only Intel PTT on one desktop." "Desktop" is supported by KI-80, fine. No change.

15. **README.md:35, minor, consistent.** "Fortnite's status ... `fully_verified`, one PC": correct, but the README note under "Rules" says every claim gives its level. The generic.md "Your published Windows requirements" table gives "PHYSICAL" for "Secure Boot with trusted keys only" and "TPM-signed boot measurements" without "one PC, first start"; add "one PC".

## Edits to the other documents
- **anti-cheat-trust-gap.md:78 (diff):** "8 online matches in Protected Gaming Mode, two of them whole, no violation and no kick (PHYSICAL, E-122)" matches E-122. Gap column ("TGOS's own verdict at match time not recorded") matches. OK. (Other lines in that file may still say "PM-2 only", see 12.)
- **vendor-submission.md header and item 3 (diff):** the E-122 service sentences match the record ("no error": the service logged only start, "already recorded" and "exited"). OK, except the "PM-2 only" slip in finding 12.
- Note that section 9's bullet about the NVIDIA card is unchanged and fine.

## Checked and found exact
- README.md:3-6 (D-018, KI-16, KI-17, no licence, nothing sent); README.md:32-41 (0.1.7/0.1.8, 45 titles 1/22/7/13/2, KI list, KI-36, 2026-12-03 read, BattlEye searched 2026-12-15).
- epic-eac.md:52-54 (8 matches, 2 whole, own EAC session); :60-62 (Bazzite chain, only UB MOK, two keys); :67-72 (12 checks for eight requirements, K-6, PM-2, virtual TPM, KI-42); :78-86 (artefacts, Ed25519, §13, no converter); :92 (E-122, "0 requirement(s)"); :94 (launcher 0.133.0, "0 failing"); :95 (17 of 19, E-068); :96 (13 of 13, E-067); :101 (KI-36); :103-105 (KI-01, 13 other checks passed, fix unreleased); :106-107 (KI-33, E-068 MOK case); :108-109 (KI-29); :110-114 (KI-47, KI-60 to KI-69, KI-62, KI-68); :115 (KI-08, E-069); :124 (service logged no error).
- battleye.md:12-13 (no Linux requirements; user space; opt-in); :40 (Unturned 14 min 45 s, nobody played, own server); :47-52 (runtime never run, KI-36, KI-29, HVCI); :62 (`TGOS-REV-1` planned, not built); :66-67 (five pending titles); :43 (VIRTUAL software rendering).
- generic.md:94-96 (14 counted); :105-113 (artefacts, dev tool, §13); :124 (13 of 13); :125 (33 s, 14 min 45 s, no kick); :136-139 (IMA not judged; no HVCI; MAA not tried); :143-146 (KI-36, KI-29, KI-33).
- Privacy: grep for home paths, e-mail, MAC, disk ids, certificates, "CST", GPU model in docs/outreach/*.md found nothing; sender fields are placeholders; the GitHub account name is allowed by CLAUDE.md rule 4.
- Links: `tools/linkcheck.py` on the four briefs and the two edited docs: 0 broken links.
