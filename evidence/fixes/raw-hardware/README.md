# A signed driver that hands root the processor's registers (E-385; D-243; KI-212)

2026-12-22, for the version after 0.1.10.

Bazzite adds about thirty drivers of its own to Fedora's kernel. They carry the kernel's own signature, so the kernel takes them in Protected Gaming Mode as well. This looked for drivers among them that give root something that the
kernel's lockdown (`lockdown=integrity`) refuses.

## What was found

`ryzen_smu` 0.1.7 is made for tools that set the power limits of AMD's processors by hand, such as `ryzenadj`. Through files in `/sys` it gives root two things: commands to the processor's power controller, and **reading and writing any register of
the processor's internal network**, at an address that root chooses. The driver says so itself. The kernel refuses root such writes on the other ways that are known here (the configuration space of PCI devices, `/dev/mem`, model-specific
registers) while the lockdown is on. The driver does not ask the lockdown ([drivers.txt](drivers.txt): it uses `pci_write_config_dword` and not `security_locked_down`).

Bazzite loads it at every start of every PC (`/usr/lib/modules-load.d/ryzen_smu.conf`), and the kernel would also ask for it by the numbers of AMD's processors. Nothing that runs by itself in the image uses it.

For a check from afar this matters: the measured kernel command line says that the lockdown is on, and the rest of the verdict takes from this that root cannot change the hardware behind the kernel's back. **What a program with root can reach
in this way was not tried.** Of the other added drivers four can write to devices, each to its own: a laptop's controller (`system76`, `ayaneo-platform`), a wireless card (`wl`) and a capture card (`sc0710`). A driver that uses I/O ports, as `nct6687`
does for fans, does not show in such a list.

On Windows, Microsoft and the makers of anti-cheat software keep lists of signed drivers of this kind and refuse them ([BE-3, WIN-6](../../../docs/requirements-matrix.md)).

## What was done

- **Protected Gaming Mode refuses the driver.** Its kernel command line carries `module_blacklist=ryzen_smu` (`data/protected-kargs.conf`). The kernel compares the name inside the signed file, so another file name does not help, and root cannot
  change the word before the next start. GRUB measures the line into the TPM, so a verifier can see the word.
- **The driver is no longer loaded by itself in General Mode**: `tgos-closed-hardware-access.conf` in `/usr/lib/modprobe.d`. systemd then passes over Bazzite's line. Without this, `systemd-modules-load.service` would fail at each
  protected start.
- `image/build/modules-check.py` stops a build in which the driver comes by itself again.

## Seen

| What | Level | How |
|---|---|---|
| An update adds the word to the protected entry of a PC with 0.1.8, after its own words | UNIT | `tests/test_update_kargs.py` |
| The build stops when the line is missing, and the driver comes by no number of an AMD processor | UNIT | `tests/test_closed_modules.py`, with the module lists of the base's own kernel |
| K-6 finds nothing wrong with the new protected line, neither this version's nor 0.1.8's, whose verifiers are in use | UNIT, by hand on 2026-12-22 for 0.1.8 | `k6_findings()` of both on the line made from `data/protected-kargs.conf` |
| A whole PC | @@VM385@@ | the VM case `a-driver-that-hands-out-the-processor` |

Not shown: a PC with an AMD processor. In the VM the driver finds no processor of its kind and hands out nothing; the case shows whether it is loaded.

## What it costs

`ryzenadj`, and other tools that set the power limits of an AMD processor by hand, need `sudo modprobe ryzen_smu` first, and work in General Mode only.

## What stays open

- **No check of a verifier asks for the word yet.** K-12, which reads the list of loaded modules and is shown and not counted, still knows `ryzen_smu` as a module of the release. To withdraw it there ([D-134](../../../docs/decisions.md#d-134)) now would
  make K-12 fail on every PC with 0.1.8 to 0.1.10, which load it at each start. It is due 30 days after the version with this change is out ([roadmap](../../../docs/roadmap.md)).
- The mainboard's service buses are another such way, for memory modules and fans. They belong to root since [D-237](../../../docs/decisions.md#d-237), and lockdown does not cover them either.
- Another signed driver with such a gift may be among the kernel's own five thousand. They were not all read.

## Review

@@REVIEW385@@
