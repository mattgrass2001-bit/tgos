# Programs no longer make the kernel load `tls` and four protocols (E-478, KI-261, D-220)

2026-12-22. The kernel of 0.1.8 and of 0.1.9's base, 7.3.6, has CVE-2026-145930 ("Dirty Wrap") in its module `tls`. A program without
root can change what the PC has in memory of a file that it can only read, for example `/usr/bin/su`, and so become root. A program that
does so [has been public](https://openwall.com/lists/oss-security/2026/12/16/7) since 2026-12-16. Nobody ran it here: the work looks at
the modules, not at the exploit.

## How it was found

[Roadmap task 9](../../../docs/roadmap.md#9-a-newer-bazzite-base-for-0110) prepares the base with kernel 7.3.9, and
[D-225](../../../docs/decisions.md#d-225) asked whether the kernels between fix a hole that a program without root can use.
[tools/flaws.py](tools/flaws.py) matches the change logs of 7.3.7, 7.3.8 and 7.3.9 with the kernel project's own CVE records
(commit `0742804f` of its repository `vulns`, 2026-12-22): 2,257 commits, 1,115 of them with a CVE. 16 speak of a user without root, or of a
namespace that such a user can make, and of a fault with memory ([list](flaws-7.3.6-to-7.3.9.txt)). CVE-2026-145930 is not among the 16, because its text
speaks of the page cache; a web search for flaws with public programs named it.

## The pinned kernel has the flaw

The kernel project's record gives every kernel from 4.20 to 7.3.8 as affected, 7.3.9 as fixed. A distribution may bring a fix earlier, so
`net/tls/tls.ko` of both bases was read out of the registry and compared: the code that the fix adds stands only in the newer one, before
`tls_sw_sendmsg_locked` calls `sk_msg_clone` ([both](tls-fix.txt)).

## How a program without root gets the module

Asking for kernel TLS itself loads `tls` only for a program with `CAP_NET_ADMIN` (`net/ipv4/tcp_ulp.c`). But a program can make a
network namespace of its own, where it may ask for network devices. For the kind `bond` the kernel starts `modprobe -q -- rtnl-link-bond`.
That loads `bonding`, and `bonding` needs `tls`. Of all modules in this kernel that an alias without a colon reaches, `bonding` is the only one that brings
`tls`. The others that need it are drivers of network cards and the like: `mlx5_core` and its companions, `cxgb4`, `csiostor`, `nfp`, `funeth`.

Any program can also make the kernel load SCTP, RDS, RxRPC (also through the file system AFS) and PF_KEY, by opening a socket. Each had a flaw
fixed after 7.3.6 that a program without root can reach by its CVE's text or its kind: CVE-2026-143083 and -143534, -143161, -146217, -146209.

## What changed

- `/usr/lib/modprobe.d/tgos-closed-tls.conf` and `tgos-closed-protocols.conf`: `blacklist` lines for eight modules. Such a line takes away a module's aliases;
  it does not stop another module that needs it, so `sctp_diag` and `kafs` are closed too.
- `image/build/modules-check.py` in the build. On both real bases it passes with the files and names every open way without them
  ([output](check-on-the-bases.txt)). There the real `modprobe` answered every alias that a program can use.
- `tls.ko` of 7.3.6 is withdrawn in `data/reference/kernel-modules.json`.
- `tests/test_closed_modules.py`: 18 faults and harmless changes planted in a small image. `tests/test_edge_cases_lab.py`: the VM case below, with 13 kinds of wrong answers.

## The independent review

A Claude session that had not seen the work reviewed the first version (`e33b27e4`), with the kernel's, kmod's and NetworkManager's sources. Its points:

| Point | What was wrong | What came of it |
|---|---|---|
| 1, stops the release | The check asked the real `modprobe` for the module's own name (`alias tls tls` stands in the index). A `blacklist` line does not stop names, so every build would have failed | It asks for aliases only; run in place on both bases |
| 2, stops the release | Two unit tests failed, and the check had no test | Fixed; tests written |
| 3, medium | Aliases, needs (`softdep`) and `install` lines in modprobe.d were not followed; a hidden file counted | The check follows the first two, refuses the third and skips hidden files. It asks `modprobe` for every alias, not only the closed modules' |
| 4, medium | The file did not say that the flaw stays open where a network card's driver loads `tls`, and two drivers were missing | Said in the file, KI-261, the guide and the notes |
| 5, low | "Nothing in this image uses them" is not exact: `lksctp-tools` has test programs for SCTP | Reworded |
| 6, low | Checks of the VM case that could not fail | Asked with root too, a control that must come each time, a bond asked for by a user |
| 7, low | Records missing | This page, D-220, KI-261 |

It found no other way to `tls`, `bonding` or the protocols for a program without root on a PC without those network cards, and says that it did not read every place
where the kernel asks for a module. Its [planted faults](review/faults.sh) ran on copies of the real base.

## In a VM

The case `what-a-program-can-make-the-kernel-load` (`lab/edge-cases.py`) asks nine times as a user without root: for a network bond, kernel TLS, the protocols, and WireGuard, which is
not closed and must come each time. [The run](https://github.com/mattgrass2001-bit/tgos/actions/runs/51093692385) of 2026-12-22 used the case as it was in commit `e33b27e4`, before the review's points 3 to 6.

| PC in the VM | Without help | Then |
|---|---|---|
| 0.1.8 ([output](vm/0.1.8-first-version.txt), 6 checks passed) | All eight modules came, `tls` with the network bond | With the two lines that the [guide](../../../docs/install-and-recovery.md#74-close-the-kernels-tls-module-on-018-dirty-wrap) gives, neither `bonding` nor `tls` came. Asked at once, not after a restart |
| The developer build of 2026-12-22 with this change over it ([output](vm/with-this-change-first-version.txt), 12 checks passed) | None came | NetworkManager made no bond. With an empty file of the same name in `/etc/modprobe.d` it did, and nothing else opened. Root loaded `sctp` by its name. After a restart without that file all were closed again |

A stricter version of the case ran the same day ([run](https://github.com/mattgrass2001-bit/tgos/actions/runs/51097150805)), with the review's points 3 to 6 in it. It also asks as root, restarts 0.1.8, and asks NetworkManager for a bond as a user:

| PC in the VM | What it showed |
|---|---|
| 0.1.8 ([output](vm/0.1.8.txt), 8 checks passed) | Again all eight modules came. With the two lines, `bonding` and `tls` stayed away, also after a restart and for a program with root in namespaces of its own |
| The developer build with this change over it ([output](vm/with-this-change.txt), 15 checks passed) | None came, without root or with it. NetworkManager made no bond, asked by a user or by root, and loaded none of them. An empty `tgos-closed-tls.conf` in `/etc/modprobe.d` brought the bond back without a restart, and opened nothing else |
| **The published 0.1.9** (`sha256:739541a9…`, [run](https://github.com/mattgrass2001-bit/tgos/actions/runs/51176436223), [output](vm/published-0.1.9.txt), 15 checks passed) | None came, neither for a user without root nor for root's nine requests. With the empty file they opened again, root loaded a closed protocol by its name, and after a restart without the file all were closed |

"With root" had a gap: the program gave up root's rights over the whole PC before it asked for kernel TLS. The case of [E-480](wider/README.md) asks for that first.

## Not shown

- The exploit was not run, neither before nor after.
- No PC has run this. The VMs have a virtual network card, and none of the cards whose driver needs `tls`.
- No PC with one of the network cards was looked at. By the module index the driver loads `tls` there, and the flaw stays open.
- Flaws in the kernel's built-in part cannot be closed by a file, for example CVE-2026-143348 (IPv6 routes), CVE-2026-143292 (TCP) and CVE-2026-146036 (IPsec). They need kernel 7.3.9.
- That no game and no launcher uses the closed protocols comes from the image's list of files and from knowledge of these programs, not from a run.
