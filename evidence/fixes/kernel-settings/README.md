# Two settings of the kernel that the base leaves open (E-548; D-270; KI-317)

2026-12-23, for the version after 0.1.10.

After the closed modules, `io_uring` and the memory addresses, we compared the configuration of the base's kernel 7.3.9 and its files in `sysctl.d` with what the kernel offers against misuse. Most of it is on already
([list](../kernel-surface/README.md#what-was-looked-at-and-left-alone)). Two settings were open and cost little.

## 1. ICMP redirects move the PC's traffic

A router can tell a computer to use another router for one address ("ICMP redirect"). It is meant for a network with two routers. Linux obeys by default, over IPv4 and IPv6. The message has to name the PC's own router as its sender, and nothing in it proves that.

[A study of 2023](https://blog.apnic.net/2023/05/29/mitm-attacks-in-public-wi-fi-networks-without-rogue-access-points/) ("Man-in-the-Middle Attacks without Rogue AP: When WPAs Meet ICMP Redirects", IEEE S&P 2023) showed how one computer in a Wi-Fi leads the traffic of
another through itself with a forged redirect. 109 of the 122 real networks that the authors tried were open to it, and the encryption of the Wi-Fi did not prevent it: the routers' network chips passed the forged message on (CVE-2022-25667 for one maker). Whatever the traffic itself encrypts (HTTPS) stays unread; names, addresses and unencrypted traffic do not, and the traffic can be stopped.

**What was done.** `60-tgos-redirects.conf` sets `accept_redirects = 0` for IPv4 and IPv6, for `all`, for `default` and for every network card. The last line is needed: for IPv4 a computer that does not forward obeys when either `all` or the card says yes, and for IPv6 only the card counts. systemd applies the lines again
when a card appears (`99-systemd.rules`).

**A gap that stays.** When somebody switches `net.ipv4.ip_forward` on and off again, the kernel sets `all.accept_redirects` back to 1 by itself (`inet_forward_change()` in `net/ipv4/devinet.c`), and the PC obeys over IPv4 until the next restart or `sudo systemctl restart systemd-sysctl` ([seen](container/redirects.txt)).
In the base, firewalld, Waydroid's network and LXC's switch forwarding on, and we found nothing that switches it off; NetworkManager's hotspot uses the switch of the single card, which does not do this. A person's own script can. A file of settings cannot close it; a rule of the firewall could, and would be one
more thing that runs at every start.

**What it costs.** The traffic goes through the PC's own router, which passes it on. In a network with a second router for some addresses, such as a VPN box, each packet makes one step more. A strict firewall in the first router can drop such traffic, because it sees only one direction of it. Then the network's
settings need a route for these addresses. **[UNTESTED]**

**What else moves traffic.** An answer of a forged DHCP server, an IPv6 router advertisement and a forged ARP answer do it too, and a PC has to believe these to be in a network at all. They stay ([KI-317](../../../docs/known-issues.md)).

## 2. The numbers in a program's filter

Every program can give the kernel a small filter for its own system calls (seccomp). Browsers, Flatpak, containers and systemd's services do. The kernel translates it into machine code, and the numbers in the filter then stand in that code as the program wrote them. So a program can place bytes of its
choice in memory that the kernel executes. That alone breaks nothing, but [published attacks](https://www.blackhat.com/docs/eu-16/materials/eu-16-Reshetova-Randomization-Can't-Stop-BPF-JIT-Spray-wp.pdf) on other flaws have used it. With `net.core.bpf_jit_harden = 1` the kernel hides each
number behind a random one, for programs without root. The kernel's own default is 0. A proposal of July 2026 would switch it on for kernels that check their indirect calls in software (quoted in [an answer to it](https://lkml.iu.edu/2607.1/08784.html)).

**What was done.** `60-tgos-packet-filters.conf` sets the value 1. The value 2 would do the same to the programs of root: the scheduler extensions that Bazzite offers for games, TGOS's own guards ([D-264](../../../docs/decisions.md#d-264)), and systemd's filters for its services. Whoever may load those owns the
kernel anyway.

**What it costs.** [E-481](../kernel-surface/README.md) had left this setting out until somebody measured it. `lab/guest/filter-cost.py` starts a small C program with a filter, under both values in turn, and takes the medians. `getppid` is a call that the filter allows by its number alone: the kernel remembers
that answer and does not run the filter again. `ioctl` is a call where the filter looks at an argument, so it runs each time.

A cloud machine (an Intel Xeon at 2.3 GHz, kernel 6.18; 25 starts for each line, 200,000 calls three times per start, the fastest of the three; [output](container/filter-cost.txt)):

| Filter | Who | One `ioctl`, setting 0 | setting 1 | Loading the filter, setting 0 | setting 1 |
|---|---|---|---|---|---|
| none | a program without root | 96.3 ns | 96.0 ns | | |
| rules like Flatpak's (132 steps) | a program without root | 114.3 ns | 114.7 ns | 0.23 ms | 0.31 ms |
| 300 comparisons (610 steps) | a program without root | 234.8 ns | 241.9 ns | 0.57 ms | 1.90 ms |
| 300 comparisons | root | 236.9 ns | 234.6 ns | 0.57 ms | 0.58 ms |

The filter with 300 comparisons costs 7 ns more for each call, and the one like Flatpak's no more than the noise (lines that should be equal differ by up to 2 ns). Loading a filter takes longer, once for each program that brings one: 0.1 ms for the shorter, 1.3 ms for the longer. Root's filters stay as they
are, which also shows that the setting does what the kernel's documentation says. A program without a filter pays nothing. "Like Flatpak's" means: written from Flatpak's lists, with the same library, and not taken from a running Flatpak.

On GitHub's machine (AMD EPYC, in the VM) the same program gave +2 and +5 ns for a call with rules like Flatpak's and -3 and +8 ns with 300 comparisons, where lines that should be equal differ by up to 1.4 ns; loading took 0.08 ms and 1.0 ms longer ([output](vm/this-build.txt)).

`/proc/kallsyms` no longer lists BPF programs, for root too. Tools that take names from there, such as `scxtop`, may show addresses instead (not tried).

## Seen

| What | Level | How |
|---|---|---|
| A redirect from a real router in a network of three (network namespaces) moves the way with the kernel's default and does not with the setting, which the base's own `systemd-sysctl` gave to the kernel. The address behind the second router answers in both cases, 4 of 4. IPv4 only | A container with the kernel 6.18, 2026-12-23 ([output](container/redirects.txt)) | `lab/guest/redirects.py` |
| A file of the base that sets another value for one card, for some cards by a pattern, or takes a card out, stops the build. So does a missing line or another value in TGOS's own files | UNIT | `tests/test_sysctl_check.py`, `tests/test_closed_modules.py` |
| A whole PC | VIRTUAL: [11 of 11 checks](vm/this-build.txt) with a developer build, IPv4 and IPv6: the redirect does not move the way, and with the kernel's own value it does. After forwarding was on and off, IPv4 obeys again, and the remedy in the settings' file helps. A user's service with a filter and a container without root run. [The published 0.1.9](vm/published-0.1.9.txt) fails 4 of the 11: it obeys, and the numbers are not hidden | the VM case `settings-of-the-kernel-that-the-base-leaves-open` |

Not shown: a real Wi-Fi network with somebody hostile in it, a network with a second router and a strict firewall, and a browser's speed.

## Looked at and left alone

- **`fs.protected_fifos = 2` and `fs.protected_regular = 2`.** systemd sets 1, which covers `/tmp` and `/var/tmp`. The value 2 adds folders that a group may write to and that have the sticky bit. The image has none that programs of two accounts share.
- **`kernel.kptr_restrict` in General Mode.** The kernel prints hashed addresses anyway; only root's programs would see less.
- **`dmesg_restrict` and `unprivileged_bpf_disabled`.** On by the kernel's configuration. `perf_event_paranoid` is 2 by the kernel's code, which leaves a program its own counters; the guards of [D-264](../../../docs/decisions.md#d-264) close those.
- **Zeroed registers and a shuffled layout of structures** (`ZERO_CALL_USED_REGS`, `RANDSTRUCT`). They need a kernel built differently, and TGOS takes the base's signed kernel.
- **`proc_mem.force_override=ptrace`.** Still open from E-481: whether Wine always writes as the tracer was not checked. *(Answered in E-578 from the source, not run: Wine and Proton 11 first write in another way. Only when that is refused do they attach as the tracer and use this file, and when that write fails they write as the tracer directly.)*

## Review

A second reader, who did not write the change, read it, ran both programs and planted faults on 2026-12-23. The settings did what they say. Twelve points came out, and all were changed: the gap with forwarding (above) was not known; "no message from a network" said too much, since DHCP, router advertisements and ARP still
work; the reason against `secure_redirects` was wrong; the build's check missed wider patterns and names with a slash in front; the unit tests did not notice a wrong value in the file for the filters, and the VM case's tests missed two planted faults; `lab/guest/redirects.py` could be overtaken by udev; the study's result
was described as more than it was; the outputs were not kept; the time to load a filter had not been measured; and a sentence on `perf` was wrong.
