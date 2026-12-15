# Independent review of the ISO publication change (2026-12-15)

A reviewer who did not write the change (a separate Claude session, read-only) read the first version (commit `c496670` on a
`claude/main-iso-publish-...` branch), ran its tests, planted faults of its own on a copy, simulated the guide's Linux commands on
small files, read `actions/attest` v4.2.2's `action.yml` at the pinned commit and checked the pins with `git ls-remote`.

**Verdict:** do not publish the first version as it stands. The script and the workflow are sound; the reviewer found no way to
get a wrong digest attested. The documents said things that had not happened.

| # | Severity | Finding | What was changed |
|---|---|---|---|
| 1 | Blocker | README, status, the guide, KI-40, D-027's note, architecture, brief-coverage, vendor-submission and the release notes said "published", "installed by hand (E-208)" and "GitHub signs it" before the release, E-208 or the attestation existed. | Split: this change keeps only the check, the workflow, the tests, D-100 (written as steps still to be carried out) and E-209's UNIT row. The wording for a published ISO waits for the upload. |
| 2 | High | The interactive ISO was called "tested" or "installed" by the release run; the release run installed only the unattended ISO (`e80482be...`). | "Built and recorded" everywhere in this change; D-100's context says that the interactive file was never installed (step 8 (b)). |
| 3 | Medium | The guide's `gh attestation verify` used only `--repo` and `--predicate-type`; any workflow of the repository on any branch could make a matching attestation. | D-100 says the check must name `--signer-workflow` and `--source-ref refs/heads/main`; the guide's later text will use the workflow header's full command and say that `gh` needs a signed-in account. |
| 4 | Medium | The guide's Linux check trusted `SHA256SUMS` from the same page, would end with a part's line, not the ISO's, and was not marked [UNTESTED]. | D-100 says the guide checks against the SHA-256 written in the guide itself; the later text will use `echo "<sha256>  <name>" \| sha256sum -c`, marked [UNTESTED] until E-209 runs it. |
| 5 | Medium | Old wording elsewhere (KI-05, guide §2.1, final-report) and no experiment row. | E-209's row added. KI-05 and §2.1 change with the published wording; final-report.md is a report of 2026-12-11 that says it is not updated. |
| 6 | Low | The stand-in `gh` ignored `--jq`, so two wrong filters passed all tests. | The stand-in now answers with JSON shaped like GitHub's and applies the real `jq`; both faults are among the 13 caught. |
| 7 | Low | `printf \| grep -q` and `awk ... exit` could fail by SIGPIPE under `pipefail` (a false failure); a `jq` or `mktemp` failure exited without a message. | A loop instead of `grep`; `awk` reads to the end; both failures now end with a message. A record with Windows line ends is read too (a new test). |
| 8 | Low | GitHub's immutable releases would keep the parts from being replaced after the check. | Named in D-100's consequences: a setting of the owner's. |

Checked and found sound by the reviewer: every failure exits 1 with a message before any output is written; exactly parts 1 to N
are joined in numeric order; `gh release download --pattern X --output -` is a real combination and the name has no glob
characters; the action inputs are right; the pins match the tags; permissions are minimal, no secret is read, and the tag
reaches the script only through an environment variable checked by a pattern; the predicate claims no more than the check;
2 x 6,214,385,664 bytes is about 12.4 GB; each part is 2,071,461,888 bytes, under 2 GiB; `cmd /c copy /b a + b + c out` is valid
from PowerShell; no personal data.
