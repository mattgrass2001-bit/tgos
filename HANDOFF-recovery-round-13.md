# Hand-off: starting, recovery and going back (rounds 13 and 14)

Paused on 2026-12-24. Nothing of this is on `dev`, and the pull request must not be merged before the list below is through. Delete this file in the last commit.

**Done:** the repairs for MX-02, 04, 06, 07, 18, 23, 26, 27, 30 and RR-09 with their tests ([record](evidence/recovery-round-13/README.md)), one independent review, and the joining with the two open branches that change the same places
(updates in an older version, [D-430](docs/decisions.md#d-430), and starts without a security chip). Neither of the two was final.

**Left, in this order:**

1. `tgos-repair-updates` can say "Done" while a folder's list (`.dirtree`) that both versions share is empty, as after a power loss. The next update then lacks that folder's files. Seen in one run with the base's own programs, not checked a second time.
   Idea, not tried: compare each `.dirtree` and `.dirmeta` object of the running version with its name (SHA-256) before and after the loading, remove the ones that don't match before it, and say "Done" only when all match. A plain update without the repair does the same with such a list.
2. With three versions, of which one has a missing list, the same program also removes the third one, which is whole. It should remove only the damaged one.
3. The second review was stopped: accounts, `tgos-labels`, `tgos-files` and planted faults were not looked at to the end.
4. Read the lab runs on GitHub's machines: 51678312882 (`way-back`, the first form; its `stick` job failed as expected, because the old case never typed the passphrase) and 51687165122 (`store` and `stick-2`, commit e6a40578).
5. Take in the last commits of the two other branches, run the whole unit tests once, then one lab run with all cases: `four-bad-starts-after-a-lost-boot-memory`, `an-account-made-after-the-update-comes-along`, `a-damaged-update-store`, `a-grub-that-the-list-does-not-know`,
   `selinux-off-a-new-password-and-on-again`, `a-setting-that-keeps-the-desktop-away` (`on-this-checkout updates`) and `a-damaged-disk-and-the-stick` (`installs`).
6. Records: the rows for E-990 to E-995, KI-600 to KI-609 and docs/status.md are drafted outside the repository. D-495, D-496, D-497 and D-499 say VIRTUAL already; that is true only once those cases have passed.
7. Empty `lab/github/request.txt` to its comments.
