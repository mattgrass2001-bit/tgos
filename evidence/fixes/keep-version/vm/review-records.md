# Review of the records (keep-version in a lab VM)

An independent reviewer (Sonnet) checked the README against the raw files; a second agent (Sonnet) tried to refute each point.

| # | Point | Verdict | Done |
|---|---|---|---|
| 0 | "No SELinux denial naming `ostree`" rests on a filtered `ausearch`; its own output was not kept | confirmed (high) | Step 3's SELinux part is "not shown"; what would close it is written down |
| 1 | The snapshot's 0.1.8 was called "pinned"; it was not | confirmed | Corrected: the pin comes from step 1 |
| 2 | The deployment of the four stopped starts is inferred | confirmed | Said, and from what |
| 3 | `set-default` and the cause of bootc's refusal are inferred; no control run | confirmed | Said; the KI-186 record linked for greenboot's own rollback |

KI-192's row in docs/known-issues.md still says "not seen in a VM". It can name this record (VIRTUAL), with the SELinux
caveat; that is left to the merge of these records.
