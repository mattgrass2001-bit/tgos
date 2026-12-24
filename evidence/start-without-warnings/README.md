# A start without warnings (E-750, E-751)

What a PC with TGOS complains about at a start when nothing is wrong with it: on the dashboard, and in the log of the start. Decisions: [D-380](../../docs/decisions.md#d-380), [D-381](../../docs/decisions.md#d-381), [D-382](../../docs/decisions.md#d-382).

## The dashboard

The first start of 0.1.10 on the development PC (2026-12-23, PHYSICAL, [record](../M5/0.1.10/real-pc/)) met every requirement: all 15 checks that count passed. The page still showed three notes. We ran the code for 0.9 on that start's status (UNIT) and looked for the cause of each note.

| Note | Cause | With 0.9 |
|---|---|---|
| K-11, red: which system files were started is not proven | No lab run has shown yet that the initrd measures them ([KI-314](../../docs/known-issues.md)). It holds for every PC | `unknown` and no failure (D-380). Grey in the Advanced view; the simple view does not name it. Any other problem of K-11 is red as before |
| K-13, question mark: the settings recorded at the start | The same missing lab run | Passes: since [D-331](../../docs/decisions.md#d-331) it needs only an initrd that writes the record |
| SB-5, warning: fixes of the boot loader | The PC still started with the older GRUB. The newer one was already written, and the next start uses it ([D-230](../../docs/decisions.md#d-230)) | Gone after the next restart (not seen yet on that PC) |
| K-14, new in 0.9: changed settings | The same missing lab run as K-11 | Grey in the Advanced view; the simple view does not name it. A change of the settings is a note as before |
| K-15, new in 0.9: fixes of the kernel | A newer Linux comes out every few days, and Bazzite and TGOS need some time | A calm grey line for the first 30 days, then a warning (D-381) |

[Pictures and all sentences](../simple-dashboard/README.md) of the simple view.

## How long a repair takes

The day of each version of Linux is the one on kernel.org's page. The image is the first of Bazzite's stable images that has this version or a newer one, by the label `ostree.linux` in GitHub's registry (`ghcr.io/ublue-os/bazzite`), read on 2026-12-24.

| Linux | Came out | First stable Bazzite image with it or a newer one | Days |
|---|---|---|---|
| 7.2.4 | 2026-09-07 | `stable-44.20260921` | 14 |
| 7.2.5 | 2026-09-11 | `stable-44.20260928` | 17 |
| 7.2.6 | 2026-09-14 | `stable-44.20260928` | 14 |
| 7.2.7 | 2026-09-21 | `stable-44.20260928` | 7 |
| 7.2.8 | 2026-09-25 | `stable-44.20261006` | 11 |
| 7.2.9 | 2026-10-03 | `stable-44.20261012` | 9 |
| 7.2.10 | 2026-10-11 | `stable-44.20261026` | 15 |
| 7.2.11 | 2026-10-15 | `stable-44.20261026` | 11 |
| 7.2.12 | 2026-10-21 | `stable-45.20261103` | 13 |
| 7.2.13 | 2026-10-26 | `stable-45.20261103` | 8 |
| 7.2.14 | 2026-10-30 | `stable-45.20261103` | 4 |
| 7.2.15 | 2026-11-01 | `stable-45.20261103` | 2 |
| 7.3 | 2026-10-19 | `stable-45.20261111` | 23 |
| 7.3.1 | 2026-10-30 | `stable-45.20261111` | 12 |
| 7.3.2 | 2026-11-06 | `stable-45.20261111` | 5 |
| 7.3.3 | 2026-11-06 | `stable-45.20261111` | 5 |
| 7.3.4 | 2026-11-10 | `stable-45.20261115` | 5 |
| 7.3.5 | 2026-11-17 | `stable-45.20261125` | 8 |
| 7.3.6 | 2026-11-23 | `stable-45.20261203` | 10 |
| 7.3.7 | 2026-11-30 | `stable-45.20261216` | 16 |
| 7.3.8 | 2026-12-06 | `stable-45.20261216` | 10 |
| 7.3.9 | 2026-12-14 | `stable-45.20261217` | 3 |

7.3.10 (2026-12-19), 7.4 (2026-12-21) and 7.3.11 (2026-12-23) were in no stable image yet. The last versions of the series 7.0, 7.1 and 7.2 came 13, 16 and 13 days after the first version of the next series.
