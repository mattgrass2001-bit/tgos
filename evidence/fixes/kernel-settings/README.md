# Two settings of the kernel that the base leaves open (E-548; D-270; KI-317)

2026-12-23, for the version after 0.1.10.

After the closed modules, `io_uring` and the memory addresses, we compared the configuration of the base's kernel 7.3.9 and its files in `sysctl.d` with what the kernel offers against misuse. Most of it is on already
([list](../kernel-surface/README.md#what-was-looked-at-and-left-alone)). Two settings were open and cost little.

## 1. A message from the network moves the PC's traffic

A router can tell a computer to use another router for one address ("ICMP redirect"). It is meant for a network with two routers. Linux obeys by default, over IPv4 and IPv6. The message has to name the PC's own router as its sender, and nothing in it proves that.

[A study of 2023](https://blog.apnic.net/2023/05/29/mitm-attacks-in-public-wi-fi-networks-without-rogue-access-points/) ("Man-in-the-Middle Attacks without Rogue AP: When WPAs Meet ICMP Redirects", IEEE S&P 2023) used such messages to lead the traffic of another computer in the same Wi-Fi
through the researchers' own. It worked in 109 of the 122 real networks that they tried, and the encryption of the Wi-Fi did not prevent it. Whatever the traffic itself encrypts (HTTPS) stays unread; names, addresses and unencrypted traffic do not, and the traffic can be stopped.

**What was done.** `60-tgos-redirects.conf` sets `accept_redirects = 0` for IPv4 and IPv6, for `all`, for `default` and for every network card. The last line is needed: for IPv4 a computer obeys when either `all` or the card says yes, and for IPv6 only the card counts. systemd applies the lines again when a card
appears (`99-systemd.rules`).

**What it costs.** The traffic goes through the PC's own router, which passes it on. In a network with a second router for some addresses, such as a VPN box, each packet makes one step more. A strict firewall in the first router can drop such traffic, because it sees only one direction of it. Then the network's
settings need a route for these addresses. **[UNTESTED]**

## 2. The numbers in a program's filter

Every program can give the kernel a small filter for its own system calls (seccomp). Browsers, Flatpak, containers and systemd's services do. The kernel translates it into machine code, and the numbers in the filter then stand in that code as the program wrote them. So a program can place bytes of its
choice in memory that the kernel executes. That alone breaks nothing, but [published attacks](https://www.blackhat.com/docs/eu-16/materials/eu-16-Reshetova-Randomization-Can't-Stop-BPF-JIT-Spray-wp.pdf) on other flaws have used it. With `net.core.bpf_jit_harden = 1` the kernel hides each
number behind a random one, for programs without root. The kernel's own default is 0. A proposal of July 2026 would [switch it on](https://lkml.iu.edu/2607.1/08784.html) for kernels that check their indirect calls in software.

**What was done.** `60-tgos-packet-filters.conf` sets the value 1. The value 2 would do the same to the programs of root: the scheduler extensions that Bazzite offers for games, TGOS's own guards ([D-264](../../../docs/decisions.md#d-264)), and systemd's filters for its services. Whoever may load those owns the
kernel anyway.

**What it costs.** [E-481](../kernel-surface/README.md) had left this setting out until somebody measured it. `lab/guest/filter-cost.py` starts a small C program with a filter, under both values in turn, and takes the medians. `getppid` is a call that the filter allows by its number alone: the kernel remembers
that answer and does not run the filter again. `ioctl` is a call where the filter looks at an argument, so it runs each time.

A cloud machine (kernel 6.18, 30 starts for each value, 200,000 calls three times per start, the fastest of the three), nanoseconds for one `ioctl` behind 300 comparisons:

| Who | 0 | 1 |
|---|---|---|
| A program without root | 232.9 | 241.3 |
| Root | 233.1 | 232.7 |

So 300 comparisons cost 8 ns more, and root's filters stay as they are, which also shows that the setting does what the kernel's documentation says. Flatpak's rules have 132 steps, and there the difference was smaller than the noise (under 1 ns). A program without a filter pays
nothing.

@@COST548@@

`perf` and `/proc/kallsyms` no longer show the names of BPF programs, for root too. Nothing in the image reads them.

## Seen

| What | Level | How |
|---|---|---|
| A redirect from a real router in a network of three (network namespaces) moves the way with the kernel's default and does not with the setting; the address behind the second router answers in both cases, 4 of 4. IPv4 only | A container with the kernel 6.18, 2026-12-23 | `lab/guest/redirects.py` |
| A file of the base that sets another value for one card, for some cards by a pattern, or takes a card out, stops the build | UNIT | `tests/test_sysctl_check.py` |
| A whole PC | @@SEEN548@@ | the VM case `settings-of-the-kernel-that-the-base-leaves-open` |

Not shown: a real Wi-Fi network with somebody hostile in it, a network with a second router and a strict firewall, and a browser's speed.

## Looked at and left alone

- **`fs.protected_fifos = 2` and `fs.protected_regular = 2`.** systemd sets 1, which covers `/tmp` and `/var/tmp`. The value 2 adds folders that a group may write to and that have the sticky bit. The image has none that programs of two accounts share.
- **`kernel.kptr_restrict` in General Mode.** The kernel prints hashed addresses anyway; only root's programs would see less.
- **`dmesg_restrict`, `unprivileged_bpf_disabled`, `perf_event_paranoid`.** On by the kernel's configuration.
- **Zeroed registers and a shuffled layout of structures** (`ZERO_CALL_USED_REGS`, `RANDSTRUCT`). They need a kernel built differently, and TGOS takes the base's signed kernel.
- **`proc_mem.force_override=ptrace`.** Still open from E-481: whether Wine always writes as the tracer was not checked.

@@REVIEW548@@
