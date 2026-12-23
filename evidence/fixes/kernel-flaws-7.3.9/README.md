# Which published flaws of 0.1.10's kernel an ordinary program can reach (E-660)

2026-12-23. Level: THEORETICAL. Every answer comes from reading; no flaw was tried, and nothing here says how one is used. We looked only at flaws that the kernel project has published and repaired. We did not look for new ones.

TGOS 0.1.10 starts Linux 7.3.9 (Bazzite's `7.3.9-ogc1.1`). By the kernel project's CVE records of this day (commit `78dc2a5b`, 21,902 records), that version has **552** published flaws. **549** of them are repaired in Linux 7.3.11, which came out on this day, and 548 already in 7.3.10 (`tools/kernel-flaws.py`):

| Where | Flaws |
|---|---|
| in files that Bazzite's kernel leaves out | 117 |
| in modules that TGOS closes to programs | 25 |
| in parts for servers, other processors and boards, and drivers of single devices ("other drivers") | 108 |
| in parts that programs use, and in devices that somebody plugs in, and radios | **302** |

We read those 302 one by one: the record, the repair, the source of 7.3.9 and the base's configuration. The list is [open-flaws.tsv](open-flaws.tsv).

## Who reaches them

| Who | Flaws | What it means |
|---|---|---|
| any program | 74 | a program without root, as it is started by a person who is signed in |
| own namespace | 11 | the same, once it has made a user namespace of its own; every program can |
| root only | 72 | the call that leads there asks for root on the PC itself |
| device or disk | 36 | somebody plugs in a crafted device, or opens a crafted disk or image |
| other hardware | 35 | a chip or a board that a gaming PC does not have |
| closed in TGOS | 31 | a part that TGOS closes to programs without root: the performance counters, multipath TCP and others ([guards](../kernel-guards/README.md)), or a closed module |
| not built or not used | 26 | the file is built, the part with the flaw is not, or nothing in TGOS leads there |
| network or radio | 13 | somebody on the same network, or near the PC |
| unclear | 4 | reading did not settle it |

So **85** of the 302 can be reached by a program without root.

**That is counted with the guards of [D-264](../../../docs/decisions.md#d-264) and without those of [D-341](../../../docs/decisions.md#d-341), which close four of the 85.** "Closed in TGOS" contains the guards of D-264 and the closed sockets of virtual machines ([D-260](../../../docs/decisions.md#d-260)); both come with the version after 0.1.10. On 0.1.10 itself 22 of those 31 are closed by nothing of TGOS's: 8 in the performance counters, 6 in multipath TCP, 5 that need packets by hand in a namespace of the program's own (GRE tunnels 3, `AF_PACKET` 1, `AF_XDP` 1), 2 in the counters of Intel graphics, and 1 in the sockets of virtual machines (`vsock`).
The kernel's own setting may stop a few of the counters there, which we did not look into. So on 0.1.10 it is up to 107. (Until a later review read the list again, this said 21 and 106: the flaw in `vsock` was counted as closed there too.)

What the 85 do, by the records and the source:

| What the flaw does | Of the 85 |
|---|---|
| writes to memory that is not its own, or uses freed memory | 24 |
| gives wrong data or wrong rights | 18 |
| nothing for security: a wrong statistic, a warning, a missing cleanup | 15 |
| a crash or a hang | 14 |
| memory that is lost, or slowness | 11 |
| shows memory of the kernel | 2 |
| unclear | 1 |

A flaw of the first two kinds could let a program take over the kernel. We did not find out for any of them whether it can; for a judge of a PC it is enough that nobody can exclude it.

## Where the 85 are

AMD graphics 9 and AMD's computing service (`/dev/kfd`) 9, the file system `ext4` 7, Intel graphics 6, cameras 5, IPv6 5, SELinux 4, `btrfs`, Bluetooth, sound and core scheduling 3 each, and one or two each in the other parts: message queues, keyrings, `nouveau`, memory management and more.

Most of these are parts that a game, the desktop or every program needs. They cannot be closed. Some could be closed at a price for other programs (AMD's computing service, music programs, core scheduling), and we decided against it ([D-341](../../../docs/decisions.md#d-341)).

By reading, the network parts that D-341 closes hold four of the 85 (CVE-2026-146383, -157555, -157643 and -157661). **Closing parts is the smaller half of the answer; the newer kernel is the repair.** How TGOS gets one sooner is in [E-663](../kernel-in-time/README.md).

## What this does not say

- It goes by the version's number. Bazzite's kernel has changes of its own, and one of them can be a repair that was taken in early.
- A flaw without a CVE is not there. The kernel project gives a CVE to most repairs that could matter for security, also to many that do not.
- The words "any program" mean that a program can get to the place. They do not mean that it can use the flaw there.
- "Other drivers" (108) were not read one by one. Nearly all need a device or a board of their own.
- Each row was read once with AI tools. A second reader then checked 206 of the 302: the 88 that the first had called reachable or unclear, and 118 others whose effect would matter if the first was wrong about who reaches them. One of the 206 answers was changed (CVE-2026-157575 is reachable on a drive with the file system XFS). The other 96 were read once.
