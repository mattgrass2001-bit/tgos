# Unfinished: a crash notice says "Files (Dolphin)" (RL-29, E-839)

`HANDOFF-rl-29.patch` is the finished change, tested and reviewed twice. It needs the second round of the crash notices (pull request 380), because both change `src/tgos/whyprogram.py`.

1. When 380 is on `dev`, restart this branch from `dev` and run `git apply --3way HANDOFF-rl-29.patch`. It was made on 380 at `4ebe333b` with pull request 390.
2. Run the unit tests of the touched files and, after a change of words, write the example files again.
3. Open the pull request without this file and the patch.
