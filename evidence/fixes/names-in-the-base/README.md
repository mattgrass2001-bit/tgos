# The build looks for the names in the base that the guards and the locked PC depend on (E-926, KI-558, KI-559)

2026-12-24, for version 0.9. Base: Bazzite 45.20261221, kernel 7.3.9-ogc1.1, systemd 262.2, KDE's kscreenlocker 6.8.4.

## What was found

- **The guards.** `tgos-kernel-guards` puts six small programs into the kernel at every start. Each is written for one hook of the kernel, its number of arguments and some members of the kernel's structures. For these guards the build looked at three lines of the kernel's configuration.
  The step for the memory guard (`image/build/memory-guard.py`) reads the types too, but notices only what that guard needs itself: a kind of entry that it does not know, and of the names that both use `task_struct.cred`, `cred.euid` and `super_block.s_magic`. With a kernel in which another name had
  changed, the build went on, and the PC would have started without one or more of the guards, with a failed service and a line in the journal.
- **Names that a protected start uses.** The memory guard finds Yama's list by its name, `ptracer_relations`, and the start line names 17 parameters of the kernel. The build looked for neither (`gen-kargs.py` asks the kernel's configuration for lockdown and BPF).
- **The locked PC.** `tgos-screen-open` reads five properties from systemd's logind, and looks for KDE's lock screen by the first 15 letters of its program. With other names an open PC counts as locked, and new USB devices and cards wait there; if KDE sets no hint and its lock screen has another name, a locked PC counts as open.

Nothing is wrong with the base of today: it has every one of these names.

## What was done

- `image/build/kernel-check.py` takes the types out of the image's own `vmlinuz`, assembles each of the six guards with everything closed, and looks for Yama's list in `System.map`. It stops the build and names the part. It takes one to three seconds (1.2 to 1.7 of processor time) and 228 MB.
- The same program looks for the 17 parameters, and prints what it saw of each:

| Parameters | The name | The value |
|---|---|---|
| `lockdown=integrity`, `intel_iommu=on`, `amd_iommu=force_isolation`, `proc_mem.force_override=ptrace`, `ima_policy=critical_data` | The kernel registers it: the text at a symbol `__setup_str_FUNCTION` | `FUNCTION`, or a table that it names, holds the address of this word |
| `efi=disable_early_pci_dma` | As above | Only as a text in the file beside the packed kernel, where the code that reads it lies. It is there as the end of `no_disable_early_pci_dma` |
| `module.sig_enforce=1`, `iommu.passthrough=0`, `iommu.strict=1`, `lsm=...`, `module_blacklist=ryzen_smu` | As above, or at a symbol `__param_str_NAME` | Not looked for: a number, a list, the name of a module |
| The six of `sysctl.*` | The last part of the name (`ptrace_scope`), as a whole text in the section `.rodata`. The folder (`kernel.yama`) is not looked for | Not looked for: numbers |

- `image/build/build.sh` asks the base's logind which properties it has (`--bus-introspect`), and looks into KDE's `libKScreenLocker` for the call that sets the hint and for the path of the lock screen's program. A search for the word `LockedHint` in logind's file would not do: it is there only as the end of
  `SetLockedHint`. A plain search in KDE's library finds nothing: its text has a zero after each letter.

An independent review found that the first version of this check looked for a name anywhere in the kernel, and so went on without seven of the 17 names: `lockdown`, `intel_iommu`, `amd_iommu`, `efi`, `lsm`, `ima_policy` and `kptr_restrict` stand there for other reasons too, as `intel_iommu` does in `detect_intel_iommu`.
The same was true of the words `integrity`, `on`, `ptrace` and `critical_data`. The table above is how it looks now.

## Seen

| What | Level | How |
|---|---|---|
| Each changed name stops the check, and the name of the part is in the message; a kernel and a desktop with every name pass | UNIT | `tests/test_kernel_check.py` with a made-up kernel in which each name stands for other reasons too, and with every parameter of the list; `tests/test_card_wait.py` |
| The base as it is passes. 28 copies of its kernel do not: a hook, two members, a number of arguments and Yama's list, each of the 17 names, and each of the six words, changed one at a time. The build's older step goes on with 27 of them (not without `cred.euid`), the first version of the check with 11 | UNIT, with the files of the real base | [output](kernel.txt) |
| What `tgos-screen-open` answers with other names; the base's logind and KDE library pass, and copies with one name changed do not | UNIT, with the files of the real base | [output](locked-pc.txt) |

On 2026-12-29 whole builds of both editions, the one for NVIDIA too, went through these checks on GitHub, and the desktop's image passed the VM cases for the guards and for the locked PC ([output](../missing-words/vm/four-other-cases.txt), E-927).

**Not shown:** the checks look for names. They do not see a hook that has other arguments of the same number, a guard that the kernel itself refuses, or a session of a new class. For those a new base goes through three VM cases ([steps](../../../docs/build-and-test.md#changing-the-base)). They also do not see a parameter that is known and does nothing, and those cases do not show that either.
`systemd.import_credentials=no`, which systemd reads and not the kernel, is not looked for. A kernel that is compiled in another way, with other kinds of addresses in its code, would stop the build at the five words of the first row although they still work; then the function has to be read before the check
is changed.
