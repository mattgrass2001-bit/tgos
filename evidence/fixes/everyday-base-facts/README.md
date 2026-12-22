# What the annoyances list says about the base: four statements completed or corrected (E-116)

**Level: UNIT at most (files and package lists read; nothing ran on a PC).** On 2026-12-15 the claims of
[docs/linux-annoyances.md](../../../docs/linux-annoyances.md) that said "not read" or "not checked" were looked at again
with what a cloud container can read: TGOS's own package lists of the base (0.1.8), Bazzite's files on its `main`
branch, upstream source, and forum threads. Each result is in the document, with its link. Every "Check on a running TGOS"
command is still **[UNTESTED]**.

| Statement | What was found | Where it is in the document |
|---|---|---|
| Item 1: does the base have the component of the hold-a-key pop-up? | Yes: `plasma-keyboard` 6.8.4 and `plasma-workspace` 6.8.4 are in the package list ([greps](package-list-greps.txt)). Whether the pop-up is on by default in 6.8.x was not read. | item 1 |
| Shutdown wait of 90 seconds ("was not checked") | Bazzite's desktop build sets `DefaultTimeoutStopSec=15s` ([file](bazzite-timeout.conf), read on `main`; the pinned base was not read; the second audit read the same file). The update units of TGOS have longer limits on purpose (600 s, 2 minutes). | "Already handled", shutdown |
| Memory maps: Fedora "raised it in 2024" | Corrected: Fedora's change was accepted for Fedora 39 in 2023 (the change page does not say that it shipped); 2024 is Arch. The development PC shows 2147483642 ([existing PHYSICAL read](../../physical/settings-2026-12-15.txt), 0.1.7). What sets it was not found: it is not in systemd v262's `50-default.conf` ([grep](systemd-v262-sysctl-grep.txt)), the only systemd file read. | "Already handled", memory maps |
| Section D: is a `prime-run` needed on Bazzite? | Not shown: three web searches and two forum threads, none about a missing `prime-run`; no package name with `prime`, `switcheroo` or `optimus` in the base lists ([greps](package-list-greps.txt)); the one fix that a second user confirmed was a Secure Boot key. Open: whether `switcherooctl` and KDE's dedicated-GPU option work on the base. | section D |
| MangoHud on a TGOS PC | `terra-mangohud` 0.8.4, 64 and 32 bits, in the lists of 0.1.7 and 0.1.8 ([greps](package-list-greps.txt)); the 0.8.x definition used by the harness was read in other 0.8.x sources, not in 0.8.4. A package-list fact, not read on a PC. | [docs/game-performance-measurement.md](../../../docs/game-performance-measurement.md) |

Not touched here: the two bullets about controllers and Plasma's idea of activity (a separate open pull request works on
them).

## Method

- Package lists: `grep` on `evidence/M4/0.1.8/base/logs/compare/rpm-new-desktop.txt` and `rpm-new-nvidia.txt` (the base of 0.1.8, Fedora 45).
- Files: `curl` of the raw file on 2026-12-15 (Bazzite `main`, systemd `v262`).
- Pages: read with a fetch tool that returns a summary of the page, so a sentence quoted from a page is the summary's quotation. The Fedora change page and the two forum threads are the ones named in the document.
- The Universal Blue forum's top threads of the quarter (24 threads, most about updates, handhelds and Gaming Mode) were looked at for a problem that fits the desktop image and has a cloud-doable fix; none was judged to fit, going by titles only. The thread "no close (X) button on any KDE windows" (Bazzite 45, 249 views) could not be found by search, so it was not read and is not judged.

## Files and how to check them again

| File | What it is | How it was made |
|---|---|---|
| `package-list-greps.txt` | `grep` of the base's package lists of 0.1.8 for the packages named above | `grep -i -E` with the package names on `rpm-new-desktop.txt` and `rpm-new-nvidia.txt` (the exact command is the first line of each block); sha256 `e09df244863d464d9ab790b35524ff1689bc4eccdadec25387ba4169afc4056c` |
| `bazzite-timeout.conf` | 36 bytes, `[Manager]` and `DefaultTimeoutStopSec=15s` | `curl https://raw.githubusercontent.com/ublue-os/bazzite/main/system_files/desktop/shared/etc/systemd/system.conf.d/timeout.conf` on 2026-12-15 (`main` moves; no commit id was recorded); sha256 `beffa0db4681012bb47fad54ad3f8df8d8d3e44353cc6914c964783662c83dd1` |
| `systemd-v262-sysctl-grep.txt` | no line with `max_map_count` | `curl https://raw.githubusercontent.com/systemd/systemd/v262/sysctl.d/50-default.conf` (56 lines), then `grep -n max_map_count`; the base ships systemd 262.2; sha256 `b32e7b2db7d331c0b91d4c9ce041057738c7bd1a0dbeaa0c25d69c8cfcd1f064` |

## Review

An independent reviewer (a separate agent, given the diff and told to break it, with access to two raw files only) wrote a list of 0 blockers, 6 faults and 7 nits.
The faults, all corrected in the text: (F1) a guess that the memory-map value "comes from a Fedora package" next to an existing PHYSICAL read of another value; (F2) a title that claimed five statements were read; (F3) a false clause that `nvidia-modprobe` is the only NVIDIA helper;
(F4) a package-name search presented as if it could show that a script is absent; (F5) a search effort that was not recorded; (F6) quotations that came through a summarising fetch tool. Of the nits, the stale method note, the vague update-unit sentence, the MangoHud wording,
the 6.8.x default, the missing link for the Secure Boot case, and the "showed" in the forum skim were corrected too; the missing record of the commands and hashes is the table above. The reviewer could not reach the Fedora, GamingOnLinux and forum pages, so those quotations are only as good as the summarising tool.
