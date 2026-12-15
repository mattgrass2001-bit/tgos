# Review of 549498c (E-107 games refresh)

Checks run: pytest bench/tests + tests/test_games_library.py: 134 passed, 8 skipped. `gen_game_matrix.py --check`: OK, 53 valid, matrix up to date. Personal-data grep over the diff: no hits.
Limits: store.steampowered.com, Epic's post and the Blizzard forum were not fetched (unreachable or not tried). WebFetch returns summaries from stored copies; quotes below are what the tool returned.

## Findings

1. MEDIUM, data/games/games.yaml (apex-legends, trust_signals, `signals: [attestation]`, `rows: [EA-2]`, kind said_missing_on_linux). The EA statement ("no reliable way ... to differentiate a legitimate Steam Deck from a malicious cheat"; "openness of the Linux operating systems...") does not mention attestation, TPM or Secure Boot. The PC Gamer page mentions attestation only in a Riot quote ("Linux does not currently afford us sufficient ability to attest boot state or kernel modules"), which is not EA's. So labelling EA's statement "Of: attestation" is our reading, and the matrix and evidence README section 4 go further. README section 4 says "Both statements are about proving the PC's state to a remote party", which the EA source does not say. Fix: drop `signals` for this entry, or require a new "none named" value; do not count it in the "Linux lacks that proof" sentence (trust_sentence says 3 titles; it should be 2 for what is quoted), or add `said` text saying the attestation reading is ours. The rendered matrix header says a publisher "names Secure Boot, a TPM or attestation"; EA did not.

2. LOW-MEDIUM, data/games/games.yaml (rust blocker). The blocker still has "in October 2022 Facepunch had said 'Don't expect to see Proton support in the near future'" in quotation marks. The cited PC Gamer page has no such line (the tool: "Not on the page"; it only says Facepunch "considered changing its stance in 2022 ... but didn't end up introducing official Proton support"). The sentence is outside the "(quoted by PC Gamer)" clause, but no source for it is linked in this change. The quote was already in origin/dev (1 hit), so it is not new, but the refresh read this source and left it in. Add its source or drop the quotation marks. The other Rust quotes match: "poorly maintained by both us and EAC due to the low user base", "if a game supports Proton or Linux, they're not serious about anti-cheat", COO (PC Gamer says COO; a related blurb says "director"), 2025-11-20.

3. LOW, bench/gen_game_matrix.py validate_trust (around the `all(x in TRUST_SIGNALS ...)`, `t.get("kind") not in TRUST_KINDS`, and `r not in rows`). Crashes with `TypeError: unhashable type: 'list'` (a traceback instead of an error line, so `--check` aborts) on: `signals: [[a]]`, `kind: [x]`, `rows: [[A]]`. Reproduced by calling validate_trust. A non-dict entry, None, a string `trust_signals`, `rows: None` and `rows: "EA-1"` are handled. Fix: test `isinstance(x, str)` before the membership checks.

4. LOW, validate_trust: `rows` are only checked to exist in requirements-matrix.md, not to be relevant (e.g. Apex `EA-2`, Fortnite `EAC-2/EAC-3`). requirement_rows returns an empty set if the file is missing, so every row is rejected (fails closed, acceptable).

5. LOW, evidence/games-refresh-2026-12-15/README.md section 3. "Valve ... read 2026-12-15" is applied to Rocket League, Sea of Thieves, Squad, Hell Let Loose, but the README itself says store.steampowered.com was unreachable and the tool gave no stored-copy date for these four. The YAML blockers say "(read 2026-12-15)" without that caveat; the README table says "the tool, no stored-copy date". No raw JSON is saved for six of the eight new titles, so the Valve ratings (including "Steam Frame ... UnsupportedAntiCheatConfiguration") cannot be re-checked from the repo. For ARC Raiders and The Division 2 the YAML does say stored copies of 2026-10-01 and 2026-09-24.

6. LOW, new-title basis. naraka-bladepoint and overwatch: the saved JSON matches the YAML (NARAKA: Playable on Deck, SteamOS, machine, fetched 2026-12-03, name "NARAKA: BLADEPOINT"; app 2357570 named "Overwatch®", Deck/SteamOS/machine all playable, fetched 2026-12-03). But for these two, `platform_requirements_satisfied` + `proton-runtime` rests on Valve's rating alone, and the anti-cheat names ("NEAC Protect", "Warden") come from AreWeAntiCheatYet only. The Overwatch support is a 2018 forum post (not fetched here). Valve's rating is per project convention a primary source, but the README admits the Throne and Liberty case (kernel-level anti-cheat disclosed, Playable) "was not reconciled", so the convention is applied inconsistently: it was excluded for a disclosure but accepted where the Steam page showed none on 2026-12-03. Not contradicted; just thin. The Division 2 relies on a Steam announcement the README says was not read today.

## Checked and correct (against sources)
- Riot LoL dev blog: quote verbatim in FAQ "What about Linux?"; date 2024-04-11. The blog is a League of Legends post; VALORANT's use of it is a Vanguard-wide inference (the `by` says so).
- VALORANT 13.11: published 2026-12-01; "(PC only) On December 11th, we're requiring all Ascendant and above players to have TPM and Secureboot enabled", "Throughout 2027, these requirements will be expanded to more ranks", "TPM and Secureboot are already required for players on Windows 11" all present. Vanguard and Linux not named. (Page also says "early 2027" for another expansion; harmless.)
- FACEIT: both quotes and "Together, Secure Boot and TPM 2.0 can create a verifiable report", published 2025-10-09, updated 2025-12-22, no Linux. The `attestation` signal is a stretch ("verifiable report" is not called attestation) but defensible, and the `said` text quotes it.
- Activision support: dated 12/08/26; MW4/Warzone/BO7 listed; "Both TPM 2.0 and Secure Boot are required to play", "restricted from playing any online game mode", Windows 10 22H2 or later / Windows 11; Secure Attestation Wizard is a local check. Correct.
- CoD Season 04 blog: 2026-06-04; "RICOCHET Anti-Cheat uses Remote Attestation to help verify important PC security settings directly with Microsoft" verbatim; MAA matchmaking-pool quote verbatim; TPM 2.0 and Secure Boot "fully compliant" list. Covers BO7 and Warzone.
- EA BF6: 2025-08-04, "Secure Boot is a requirement to play Battlefield 6 on PC", "related dependent security features like TPM", "Virtual Machines and Emulation" in a list, no Linux. The `signals` includes tpm (fine, "TPM" is named).
- Ubisoft Year 11: 1/30/2026; "R6 ShieldGuard Secure Platform", "It will first be deployed in Top of the Ladder, the codename for an upcoming highly competitive playlist"; no TPM or Linux. Note: the page text read is "R6 ShieldGuard Secure Platform helps secure the game environment..."; the YAML quotes "a new layer of protection built around Secure Boot technology", which the tool did not return in its excerpts (not confirmed or refuted; recheck).
- Delta Force CYM3EF: 12/19/2025; "This verification happens only once when you enter the Game Lobby", one-week storage, "We do not check your personal files."; no Linux/VM/Steam Deck. The naming of ACE was not confirmed by the tool.
- Rocket League 2026-04-28: both quotes verbatim.
- Apex quotes ("no reliable way ...", "claiming to be a Steam Deck", "openness of the Linux...") verbatim, 2024-10-31; see finding 1 for the signal label.
- Rust: see finding 2.
- Kinds (said_missing_on_linux / required_on_windows) fit for Riot, VALORANT, CoD, FACEIT, BF6, R6, Delta Force. Warzone and BO7 share one entry text (fine).
- Code: render_trust/trust_sentence only run after validation, so an unknown kind cannot reach render via the normal path (render alone would KeyError). `--check` works. The README's "tests-on-old-code" claim was not re-run.

## What was done about the findings (by the author, after the review)

1. Apex Legends: kept `said_missing_on_linux` with `attestation`, and the entry's `said` now says that EA names neither
   attestation, Secure Boot nor a TPM and that the reading is ours. The header sentence of the matrix says "as we read it",
   and the record's section 4 says which statements name attestation and which do not. A test checks that the Apex entry
   keeps that note.
2. Rust's 2022 quote: checked against the linked GamingOnLinux article of 2022-10-07, which quotes Facepunch's producer:
   "Don't expect to see Proton support in the near future, but we hope to have it enabled someday." Left as it is.
3. `validate_trust` now checks that kind, signals and rows are strings before looking them up; three new test cases
   (`kind: [..]`, `signals: [[..]]`, `rows: [[..]]`) return an error line instead of raising.
4. Rows are checked for existence only: left as is (a row's relevance to a title is a judgment, recorded in the entry).
5. Valve reads: the four titles now say "read 2026-12-15 through a web-fetch tool; raw report not saved", and the record
   says these six ratings cannot be checked again from the repository.
6. Thin evidence: The Division 2's Steam update was read; it does not name EAC or Proton, so the entry now rests on
   Valve's rating and says what the update says. Overwatch's forum post was read; the entry quotes it and says the poster
   is not marked as staff. The rule for Throne and Liberty against NARAKA and Overwatch is written down in the record
   (a kernel-level disclosure contradicts a user-space Linux path; the other two disclosed none).
   Not confirmed by the reviewer: the Ubisoft phrase came back verbatim in the author's own read of the page on
   2026-12-15 ("we're introducing the R6 ShieldGuard Secure Platform, a new layer of protection built around Secure Boot
   technology"); the Delta Force page uses "ACE", and its two-switch sentence is now quoted verbatim.
