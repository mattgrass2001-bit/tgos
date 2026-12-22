# Android's driver is for root only (E-383; D-241; KI-268)

2026-12-22, for the version after 0.1.10.

`binder` is the driver through which Android's programs talk to each other. Fedora's kernel has it built in, for Waydroid (`CONFIG_ANDROID_BINDER_IPC=y`, `CONFIG_ANDROID_BINDERFS=y` in the configuration of the base's kernel 7.3.9). A program
reaches it through the file system `binderfs`, and the kernel lets every program mount that in a user namespace of its own. So every program of every account can talk to a driver that on a gaming PC only Waydroid needs.

The kernel project's list of CVE records (state of 2026-12-22) has 26 for this driver since 2021, seven of them from 2026, and 16 more for its newer version in Rust, which the base does not build. The kernels of 0.1.8, 0.1.9 and the new base
have the fixes of all of them that name a fix. One older flaw, [CVE-2019-2215](https://access.redhat.com/security/cve/CVE-2019-2215), could give a program more rights on phones. **No open flaw is known here.** This takes the driver away before
the next one is found.

## Why it needs a guard

The modules that TGOS closes ([D-220](../../../docs/decisions.md#d-220) and after) stay away because nobody loads them. This driver is part of the kernel itself, and there is no setting for it. What was looked at and left:

| Way | Why not |
|---|---|
| The kernel parameter `initcall_blacklist=binder_init` | Waydroid would stop working, and the policy reports this parameter in every mode |
| A rule in SELinux's policy | TGOS leaves the base's policy alone ([D-015](../../../docs/decisions.md#d-015)), and a person's programs run unconfined |
| systemd's `RestrictFileSystems=` | it holds for one unit's own group of processes and not for the units inside a person's session |
| A kernel of TGOS's own | the project builds none |

## What was done

`tgos-android-driver.service` puts a guard into the kernel at each start, before anybody can log in: a program of the kind BPF LSM with 11 instructions, at the place that the kernel asks for each new mount. It refuses `binderfs` when the mount
belongs to a user namespace other than the PC's own, and lets everything else go on. A refusal by another guard before it stands. Waydroid mounts its `binderfs` as root, outside of such a namespace, and does not notice.

`tgos-android-driver` is a Python program without a compiler or a library for this. It writes the instructions itself and takes the places of the three values that they read from the kernel's own description of its types
(`/sys/kernel/btf/vmlinux`), so a new kernel needs no change. If something does not fit, it says "every program can still reach Android's driver", with the reason, and the unit stands as failed; the PC starts as usual. The build stops at a
kernel that has the driver and lacks what the guard needs.

## Seen

| What | Level | How |
|---|---|---|
| The instructions, run in a small model of the kernel's machine: `binderfs` in a user namespace is refused at any depth, root and other file systems pass, another guard's no stands | UNIT | `tests/test_android_driver.py` |
| The places are read from made-up descriptions of a kernel with every kind of entry, and a wrong or short description, a missing place or a refusal by the kernel ends with the message | UNIT | the same |
| A whole PC | @@VM383@@ | the VM case `androids-driver-and-programs` |

Not shown: Waydroid itself with the guard (its mount as root is shown), a real PC, and the driver's own behaviour: the lab only mounts `binderfs` and never opens the driver.

## What stays open

- **While Waydroid runs, every program can use its driver:** Waydroid gives its device files to all accounts (mode 666), because its programs need them. A PC on which nobody has set Waydroid up does not have them
  ([D-240](../../../docs/decisions.md#d-240)).
- Root can take the guard out. It holds back programs without root, not root.
- Between the kernel's start and the unit only the system's own services run.
- The guard is refused by a kernel that forbids BPF programs altogether. No TGOS mode does that.

To leave the driver open to every program again: `sudo systemctl mask tgos-android-driver.service`, and restart the PC. **[UNTESTED]**

## Review

@@REVIEW383@@
