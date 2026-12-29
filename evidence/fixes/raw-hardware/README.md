# A signed driver that hands root the processor's registers (E-385; D-243; KI-212)

2026-12-22, for the version after 0.1.10.

Bazzite adds about thirty drivers of its own to Fedora's kernel. They are signed with Universal Blue's key, which the kernel trusts, so it takes them in Protected Gaming Mode as well. This looked for drivers among them that give root something that the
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
- **The driver is no longer loaded by itself in General Mode**: `tgos-closed-hardware-access.conf` in `/usr/lib/modprobe.d`. systemd then passes over Bazzite's line. (In Protected Gaming Mode systemd reads `module_blacklist=` itself and
  passes over the line anyway.)
- **Bazzite's fix for the keyboard of Framework laptops with an Intel processor uses another word.** The kernel keeps only the last `module_blacklist=` of its line, and Bazzite's `bazzite-hardware-setup` puts `module_blacklist=hid_sensor_hub`
  on such laptops. Behind TGOS's word it would let `ryzen_smu` in again, and before it the keyboard's brightness keys would stop working. The build makes `modprobe.blacklist=hid_sensor_hub` of it. All words of that name count, and it does the
  same here: the driver comes only by the keyboard's number. A laptop that has the old word goes through Bazzite's setup once more after the update, which changes the word and restarts the PC once.
- **K-6 says it when a later `module_blacklist=` takes a name away again**, as a note that is not counted.
- `image/build/modules-check.py` stops a build in which the driver comes by itself again.

## Seen

| What | Level | How |
|---|---|---|
| An update adds the word to the protected entry of a PC with 0.1.8, after its own words | UNIT | `tests/test_update_kargs.py` |
| On made-up Framework laptops the changed script asks for the new word and the end of the old one, once; on other PCs, and when the PC's owner took the word away, it does nothing. A script that differs from the one that was read stops the build | UNIT | `tests/test_framework_keyboard.py`; the step was run by hand on the base's own script |
| K-6 names what a later word of the same name takes away, and nothing for the cases in which the kernel keeps the word before | UNIT | `tests/test_closed_modules.py` |
| The build stops when the line is missing, and the driver comes by no number of an AMD processor | UNIT | `tests/test_closed_modules.py`, with the module lists of the base's own kernel |
| K-6 finds nothing wrong with the new protected line, neither this version's nor 0.1.8's, whose verifiers are in use | UNIT, by hand on 2026-12-22 for 0.1.8 | `k6_findings()` of both on the line made from `data/protected-kargs.conf` |
| A whole PC | VIRTUAL, 2026-12-22: 12 of 12 checks on a build with the new base ([output](vm/new-base.txt)). In Protected Gaming Mode the kernel took the word, systemd passed over Bazzite's line, and root got "Operation not permitted" by the driver's name and with its file under another name. General Mode started without the driver; with the PC owner's empty file it came again, and without the file root loaded it by its name. With 0.1.8 the driver was loaded in both modes ([output](vm/0.1.8.txt)) | the VM case `a-driver-that-hands-out-the-processor` |

Not shown: a Framework laptop, and a PC with an AMD processor. In the VM the driver finds no processor of its kind and hands out nothing; the case shows whether it is loaded.

## What it costs

`ryzenadj`, and other tools that set the power limits of an AMD processor by hand, need `sudo modprobe ryzen_smu` first, and work in General Mode only.

## What stays open

- **No check of a verifier asks for the word yet.** *Later:* from 0.9 on PM-1 warns when the word is missing, at a verifier too; the verdict does not count it (KI-552, [D-472](../../../docs/decisions.md#d-472)). K-12, which reads the list of loaded modules and is shown and not counted, still knows `ryzen_smu` as a module of the release. To withdraw it there ([D-134](../../../docs/decisions.md#d-134)) now would
  make K-12 fail on every PC with 0.1.8 to 0.1.10, which load it at each start. It is due 30 days after the version with this change is out ([roadmap](../../../docs/roadmap.md)).
- The mainboard's service buses are another such way, for memory modules and fans. They belong to root since [D-237](../../../docs/decisions.md#d-237), and lockdown does not cover them either.
- Another signed driver with such a gift may be among the kernel's own five thousand. They were not all read.

## Review

An independent reviewer checked the change on 2026-12-22, by reading and with the unit tests and the base's files. The first VM had stopped at the same time at what was its first finding: the build refused the image, because a program of the base sets another value
for a protected word. What it found, and what changed:

- The kernel keeps only the last `module_blacklist=`. So the word clashed with Bazzite's fix for Framework laptops, in both directions, and "a verifier can see the word" was not enough. Bazzite's fix uses the other word now, the build stops at a second word of that name in the
  image's parameters, K-6 notes a later one, and the lab reads which word the kernel took.
- The reason for the line in modprobe.d was wrong: systemd reads the kernel's word itself, and nothing would have failed in Protected Gaming Mode. The line is for General Mode.
- The driver does not have the kernel's own signature, but Universal Blue's.
