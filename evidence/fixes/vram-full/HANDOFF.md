# Unfinished: KI-82, the picture stalls when the card's memory is full (paused 2026-12-22 03:59 UTC by the owner)

Nothing here is reviewed. Numbers for this work: E-440 to E-449, D-205 to D-209, KI-245 to KI-249. None is recorded in DEVELOPMENT.md yet.

- **Read in the source (THEORETICAL).** (1) `amdgpu_dm_plane_helper_prepare_fb` reserves the picture without a ww ticket since `f06e2167055f` (5.19), so TTM only tries locks and does not
  wait for a game's buffers, which share one lock. 5.3 to 5.18 had the ticket on purpose. A ticket alone is not enough: the lock class is wait-die, so a younger ticket gets `-EDEADLK`.
  (2) `dmemcg-booster` protects `app.slice` only; KWin and Xwayland sit in `session.slice` with `dmem.low` 0, so a boosted game may push their buffers out first (`protection.py`).
  (3) On GFX12 a picture with DCC needs one free block of a power of two, larger than the picture.
- **Read on the development PC (PHYSICAL).** `session.slice` and KWin's service: `dmem.low` 0; `app.slice`: the whole card; KWin used 408 MB, at most 743 MB. The raw reading is not in the repository yet.
- **Not started:** `bench/vramfull.py` (runs the two arms, restores the setting), tests, records, notes and patch for upstream, review. `wlframes.py` has never run against a compositor;
  `vkload.py` ran only on a software driver.
- **Waiting for the owner:** the card about the two tests. Building a test kernel in the cloud container was refused twice by auto mode: do not retry without a yes there.
