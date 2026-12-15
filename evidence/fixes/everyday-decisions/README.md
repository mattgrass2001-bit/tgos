# Open decisions of the everyday-annoyances work (E-115, D-090, D-091)

**Level: THEORETICAL (derived from source and pages, never exercised). Nothing here was run on a PC.** On 2026-12-15 the thread listed what in
[docs/linux-annoyances.md](../../../docs/linux-annoyances.md) needs a decision and gave each a recommendation. The
project's coordinator told the thread to go with the recommendations as working defaults. **The owner has not answered these
questions** and can overrule any of them; the records say what would change each one.

| Question | Recommended answer (not the owner's) | Record |
|---|---|---|
| An SELinux policy module for old Source engine games (missing sound and custom maps)? | No | [D-090](../../../docs/decisions.md#d-090), [KI-120](../../../docs/known-issues.md) |
| Keep the `game-performance` stand-in; keep the three defaults that give something up; no DualSense rule; no NVIDIA cleanup variable | Yes, yes, no, no | [D-091](../../../docs/decisions.md#d-091) |

## What was read for D-090 (2026-12-15)

Pages were read with a fetch tool that returns a summary of the page, so a sentence quoted from a page below is the
summary's quotation, and the full pages are the sources named in the decision.

- Bazzite's page of [common gaming issues](https://docs.bazzite.gg/Gaming/Common_gaming_issues/), section "Source 1 Engine Audio and Custom Content Bugs": it names only Left 4 Dead 2; the steps are `sudo -i`, `cd /tmp`,
  `ausearch -c 'hl2_linux' --raw | audit2allow -M my-hl2linux`, `semodule -X 300 -i my-hl2linux.pp`, a restart, and an optional removal of the `.pp` file; it says not to try the workaround "until you run into issues",
  that SELinux configuration is meant for advanced users, that misuse can break other components, and that it is at the person's own risk (the summary's words, not the page's).
- A forum answer ([Answer Overflow thread](https://answeroverflow.com/m/1250417362314723348); date not shown) says the log shows `execheap` denied for `hl2_linux` and that the same two commands fix it. The denial text itself is not quoted there.
- The Fedora Discussion page of the Copr project `kylegospo/hl2linux-selinux` (posted 2023-03-04) describes it as "SELinux policy modules for use with hl2_linux (Team Fortress 2). Resolves issues with missing audio." The Copr page itself was
  refused (a bot check), so only that description was read.
- [`sources/unconfined.if.excerpt`](sources/unconfined.if.excerpt): in Fedora's policy (branch `rawhide`) an unconfined domain gets `execheap` on itself only under the boolean `selinuxuser_execheap`;
  `execmem` is allowed unless `deny_execmem`, and `execstack` only under `selinuxuser_execstack`. The default value of `selinuxuser_execheap` was not found (about 40 paths of the policy repository were tried by the reviewer and none declares the tunable); if the post that names `execheap` is right, it is off by default. The branch is `rawhide`; the base ships `selinux-policy-targeted` 45.28 (and 45.24 in the 0.1.7 base), whose source was not read.
- [`sources/ublue-os-selinux-workarounds.spec`](sources/ublue-os-selinux-workarounds.spec) and [`sources/ublue_os_composefs_execmem.te`](sources/ublue_os_composefs_execmem.te)
  (ublue-os/packages, `main`, fetched 2026-12-15; the commit id was not recorded, and `main` can differ from the package in the base): the package `ublue-os-selinux-workarounds`, which the base lists (0.1-1.fc45 in
  [the base's package list](../../M4/0.1.8/base/logs/compare/rpm-new-desktop.txt)), installs one module,
  `allow kernel_t self:process execmem;`, a narrow temporary mitigation for a Linux 7.0 composefs problem (the spec's own words). It does not touch `execheap`. The spec says `License: Apache-2.0`; the excerpt of Fedora's policy is under the GPL; the repository has no licence of its own yet (KI-16), and these are short extracts kept as evidence.
- openSUSE Security, [SELinux: finding an elegant solution for emulated Windows gaming on Tumbleweed](https://security.opensuse.org/2025/06/06/selinux-gaming.html) (2025-06-06): the workaround for Proton and Wine was the boolean `selinuxuser_execmod`;
  openSUSE rejected turning it on for everybody (as summarised: it would take away a protection mechanism) and made the RPM versions of Steam and Lutris pull in a package that enables it. As summarised, Flatpak apps get nothing.

## What was not shown

- What the Bazzite module contains. By the structure of the policy it is probably `allow unconfined_t self:process execheap;`, the same permission as the boolean gives, for every program in that domain (the boolean covers other unconfined domains too). That is an inference. A PC run
  that keeps the `ausearch` and `audit2allow` output would settle it (KI-120).
- That the denial is `execheap` (one post), that it is the MP3 decoder, and how many people meet it.
- That a process can change the name that `ausearch -c` matches (`prctl(PR_SET_NAME)`): general knowledge of the manuals `prctl(2)` and `ausearch(8)`, not read for this record and not tried.
- That the games otherwise start and play on TGOS, that the game runs in the person's `unconfined_t`, and that a local module survives an update.

## Files

- `sources/`: the three files above, as read.
