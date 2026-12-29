# Round 7: Protected Gaming Mode, the guards and the locked PC (E-826)

### PG-01 With Secure Boot off, the normal start refuses every driver from outside the kernel (Xbox dongle, some wheels, Broadcom wl, NVIDIA), and no text says so

high, now and then, shown by a run, 0.1.10 has it

- **State:** repaired in the texts ([E-923](../fixes/secure-boot-off/README.md), KI-554): the drivers still wait for Secure Boot
- **When:** Secure Boot is off (firmware reset or firmware update, another system needs it off, or off since the installation) and TGOS starts in Protected Gaming Mode on a PC that needs a driver from outside the kernel: xone dongle, Broadcom wl, some wheels, or the NVIDIA image.
- **What happens:** Secure Boot is off (firmware reset, or off since the installation, which the installer allows) and TGOS starts in Protected Gaming Mode. The kernel does not read the list with Universal Blue's key then, so signature enforcement refuses all these drivers; General mode loads them, and TGOS says only that the PC does not meet the requirements.
- **Smallest repair:** Add one sentence to the four texts about Secure Boot being off (SB-1's advice, the installer's page, the switch tool, the help page): some drivers, such as NVIDIA's, do not load until it is on again, and General mode loads them until then. Correct the wording of criterion 11.8.
- **Test:** VM: the existing case a-firmware-update-that-loses-the-settings, with `modprobe xone_dongle` and `modprobe wl` in both modes and a check of the text. The NVIDIA image needs real hardware: which picture it shows then.
- **Seen in:** Own VM runs in a scratch folder: the base's kernel 7.3.9-ogc1.1 on OVMF without Secure Boot, with Universal Blue's certificate stored in the variable MokListRT. log2, `lockdown=integrity module.sig_enforce=1`: 'MokListRT is there, 1514 bytes', keyring '.platform: empty', '/mods/intree.ko: loaded', '/mods/xone_gip.ko: Key was rejected by service', the same for hid-logitech-new, nct6687 and hid-tmff-new, kernel log 'Loading of module with unavailable key is rejected'. log3, without these words: 'xone_gip.ko: loaded' (taints the kernel). Source v7.3 load_uefi.c: 'the MOK/MOKx can not be trusted when secure boot is disabled; if (!arch_get_secureboot()) return 0'. All 33 modules in the base's extra/ carry Universal Blue's signature. TGOS's own lab log already has it for 0.1.10: evidence/fixes/lab-checks/vm/a-firmware-update-that-loses-the-settings.txt:4 ff., 'Failed to insert module hid_hori: Key was rejected by service' and more, but criterion 11.8 only says that the PC starts. Bazzite warns of this in 96-bazzite-anticheat.just ('with it off lockdown stops Bazzite's drivers, like NVIDIA's, from loading'). TGOS's texts do not: kernel_key.py:57, tools/switch-from-bazzite.py:184, src/tgos/policy/checks.py:255, docs/install-and-recovery.md:753. No record in known-issues.md or the release criteria names it. The wl driver, the xone dongle and the NVIDIA image were not run.

### PG-02 A Razer keyboard or mouse that comes as a new device at the locked PC goes dead at once

high, now and then, shown by a run, new since 0.1.10

- **State:** repaired ([E-921](../fixes/razer-while-locked/README.md), KI-551); no real Razer device was tried
- **When:** The screen is locked, or the login screen has been up for more than about a minute. A Razer device from openrazer's list (USB maker 1532, about 230 models) is plugged in, or a known one comes back (wake-up, KVM switch, dock) after another new keyboard or mouse came during the same lock.
- **What happens:** The PC is locked and a Razer device from openrazer's list is plugged in: a new one, a known one at another port, or a known one that comes back after another new HID device has set the switch. TGOS sets ignore_special_drivers=1 and gives it hid-generic; the base's razer_mount then takes hid-generic away, the kernel refuses razerkbd or razermouse, and the device has no driver until the PC is unlocked by other means or restarted.
- **Smallest repair:** In look(), while the switch is on, bind each HID device without a driver to hid-generic again. Also let the build change razer_mount so that it ends at once while /sys/module/hid/parameters/ignore_special_drivers is 1.
- **Test:** UNIT: razer_mount on a made-up /sys with a bind that refuses, then look() on the Kernel stand-in, expecting hid-generic. VM: the case of E-552 with the rule copied for QEMU's keyboard 0627:0001, typing the password at the lock screen. Real hardware: one Razer keyboard.
- **Seen in:** Run 1: the base's usr/lib/udev/razer_mount on a made-up /sys whose razerkbd/bind refuses (/dev/full as stand-in): 'Unbinding ... from hid-generic', 'Binding ... to razerkbd', 'printf: write error', 'exit 1'; nothing binds hid-generic again (razer_mount:4 set -e, :45-51). Run 2: TGOS's program on the Kernel stand-in of tests/test_devices_while_locked.py: after look() {'1-1:1.0': 'hid-generic'} switch 1; after razer_mount and 5 more looks the HID part has no driver, the USB part has 'usbhid', can_type False; after open() it works and no name was written for the notice. Read, not run: Linux v7.3 drivers/hid/hid-core.c:2764-2782 and 2827 return -ENODEV for every special driver while the switch is 1, and drivers/base/bus.c bind_store passes that on. The stand-in kernel was not the real one, and no Razer device was tried. razer_mount is executable in the base, 99-razer.rules is not changed by the build (image/build/card-wait.py:35 only lists it as 'no disk'), and no record names the case. Corrections: a known keyboard that comes back to the same port while the switch is still 0 works; the help page (docs/when-something-goes-wrong.md:234) does name the restart with the keyboard plugged in; any keyboard of another maker unlocks the PC. v0.1.10 does not have the program.

### PG-07 A line for debugfs in /etc/fstab without `nofail` stops the normal start of 0.9 in emergency mode

high, rare, shown by a run, new since 0.1.10

- **State:** repaired ([E-920](../fixes/debugfs-line/README.md), KI-550)
- **When:** The player once added `debugfs /sys/kernel/debug debugfs defaults 0 0` (or the same with mode= or gid=, for a graphics or fan tool) to /etc/fstab, without `nofail`. It works in 0.1.10. Then the update to 0.9 and a protected start.
- **What happens:** The person once wrote a debugfs line into /etc/fstab, which works in 0.1.10. After the update the memory guard refuses the mount, local-fs.target fails, and every Protected start ends in emergency mode; General mode has no guard and is not affected.
- **Smallest repair:** Ship a drop-in /usr/lib/systemd/system/sys-kernel-debug.mount.d/50-tgos.conf with `[Unit] ConditionKernelCommandLine=!tgos.mode=protected`. It also applies to the unit made from /etc/fstab: with it the same VM start skipped the mount and went on (run s5).
- **Test:** VM: the line in /etc/fstab of an installed PC, one Protected and one General start, with and without the drop-in. UNIT: the drop-in is in the image.
- **Seen in:** Own VM runs in a scratch folder with the base's kernel, the base's systemd 262.2 and its fstab generator, and TGOS's real memory guard built with image/build/memory-guard.py ('GUARD exit 0'). s1, line `debugfs /sys/kernel/debug debugfs defaults 0 0`: 'Failed to mount sys-kernel-debug.mount', 'Dependency failed for local-fs.target', 'Triggering OnFailure= dependencies', 'EMERGENCY MODE'. s2, with nofail: the start goes on. s3, the same line without the guard (as in 0.1.10): mounted, the start goes on. s4, no line: the start goes on. It was a small system without the whole image and without greenboot. docs/when-something-goes-wrong.md:229 describes the same way for rare file systems, not for debugfs. D-348 does not mention /etc/fstab.

### PG-03 Challenge-response with a YubiKey (KeePassXC, ykchalresp, ykman otp calculate) has no access to the key

medium, now and then, shown by a run, 0.1.10 has it

- **State:** repaired ([E-925](../fixes/yubikey-and-tablet-nodes/README.md), KI-556); no real key was tried
- **When:** A YubiKey with its keyboard (OTP) interface switched on. A person without root opens a KeePassXC database with challenge-response, or runs ykchalresp or `ykman otp`. Both modes.
- **What happens:** A YubiKey with its keyboard (OTP) interface on: TGOS takes the person's right to its USB node and its OTP hidraw node, which the base gives on purpose. Challenge-response without root is refused, while FIDO logins, typed codes and the smart-card part stay; the documented way back opens only the hidraw node, not the USB node that libusb needs.
- **Smallest repair:** Add ENV{ID_SECURITY_TOKEN}!="1" to the USB line and to the last hidraw line of rule 72 (tried in the model: both nodes come back, the key's event node stays closed). Or document a rule for both nodes, with KeePassXC's error words on the help page.
- **Test:** UNIT: the udev model with the base's 69-yubikey and 70-uaccess rules: USB node with :030101:030000:0b0000: and the OTP hidraw node keep uaccess, the event node and an ordinary keyboard do not. Real hardware: `ykchalresp -2 test` and a KeePassXC database.
- **Seen in:** Ran the udev model of tests/test_input_access.py in a copy, with the base's real 60-openrgb, 69-yubikey, 70-uaccess and 73-seat-late rules. For product 0407: 'base usb True otp-hidraw True fido-hidraw True', 'TGOS usb False otp-hidraw False fido-hidraw True'; the same for 0405, 0403 and 0401. The help's own kind of rule (SUBSYSTEM hidraw) gives 'usb False otp-hidraw True'; one more line for the USB node gives True for both. ykchalresp uses libusb (strings of the base's libykpers-1.so.1). The base's ykman/_cli/otp.py:710 says 'Calculate over USB is only available over OtpConnection', so pcscd is no way around it for challenge-response. Rule lines: image/files/usr/lib/udev/rules.d/72-tgos-input-access.rules, the line with 030101 and the last hidraw line; v0.1.10 has the same lines. No document names YubiKey for this. KeePassXC itself was not run; a CachyOS forum report quotes its words 'Hardware key USB error: Access denied (insufficient permissions)'.

### PG-04 A protected start that lacks one of three hardening words still counts as fully protected, and no text names it

medium, now and then, shown by a run, 0.1.10 has it

- **State:** repaired ([E-922](../fixes/missing-words/README.md), KI-552)
- **When:** The protected entry lacks proc_mem.force_override=ptrace, module_blacklist=ryzen_smu, efi=disable_early_pci_dma or ima_policy=critical_data, and tgos.mode=protected is still there. This comes from `sudo rpm-ostree upgrade` by hand on a PC with added packages, an update cut short between loading the version and adding the words, a busy rpm-ostree (KI-283), or a word deleted by hand.
- **What happens:** The entry has tgos.mode=protected but lacks efi=disable_early_pci_dma, proc_mem.force_override=ptrace or module_blacklist=ryzen_smu, for example after `sudo rpm-ostree upgrade` by hand from 0.1.10 on a PC with added packages. Every check, the dashboard and `tgos mode status` stay as with all words, and later updates do not add the word; a missing ima_policy=critical_data shows only as a warning in K-12, which is not counted.
- **Smallest repair:** Let PM-1's text and `tgos mode status` compare the command line with the running image's /usr/lib/bootc/kargs.d/10-tgos-protected.toml and name each missing word with `ujust tgos-restore-parameters`, without counting it. Correct the sentences in tgos-update-kargs, KI-08 and D-060.
- **Test:** UNIT: take each word of data/protected-kargs.conf out of the line in turn; each must change a status or a text, or stand on a written list. VM: one start with a word deleted by `rpm-ostree kargs --delete`.
- **Seen in:** Ran appraise() of tests/test_deployment_pin.py in a copy, with the protected line lacking one word at a time, local and remote. Local: 'efi=disable_early_pci_dma -> met {}', 'proc_mem.force_override=ptrace -> met {}', 'module_blacklist=ryzen_smu -> met {}', no status and no text changed, and mode_from_cmdline says 'protected'. Remote: the same empty difference. ima_policy is different: tests/test_ima_critical_data.py::test_the_genuine_0_1_8_start_without_the_word_still_warns passes (K-12 'warn'), and checks.py:1303-1309 names the word there. Ran tgos-update-kargs with tests/test_update_kargs.py's stand-in, a running entry that lacks the word and an update that adds another word: 'RESULT module_blacklist=ryzen_smu 0 in staged: False', the same for the other three. False promises: tgos-update-kargs:21 and :278, D-060 'tgos status names a missing one', KI-08 'the verdict fails until it is put back'. docs/threat-model.md:214 admits it for ryzen_smu only ('No check of a verifier asks for the word yet'), and D-243 rejected counting that one. v0.1.10 has efi= and ima_policy= in its list and no check for efi=; the other two words are new in dev.

### PG-11 Bazzite's recipe for OpenTabletDriver ends with success, but TGOS's rule takes the USB node of many tablets away again, so the tablet is not found

medium, now and then, shown by a run, 0.1.10 has it

- **State:** repaired ([E-925](../fixes/yubikey-and-tablet-nodes/README.md), KI-557); no real tablet was tried
- **When:** `ujust opentabletdriver install`, a restart, and a tablet with a boot mouse or boot keyboard interface (for example Huion 256c:006e).
- **What happens:** After `ujust opentabletdriver install` the recipe's file 71-opentabletdriver.rules gives the tablet's nodes to the person, and TGOS's file 72 removes that from the USB node when the tablet has a boot keyboard or boot mouse interface. OpenTabletDriver opens that node to read the names by which it recognizes such tablets, and the recipe has also blacklisted the kernel's drivers hid_uclogic and wacom.
- **Smallest repair:** Let the build change the recipe so that it installs its file under a name between 72-tgos-input-access.rules and 73-seat-late.rules, and removes the same name at uninstall. Add a line to docs/linux-annoyances.md for PCs that already have the file 71.
- **Test:** UNIT: the udev model with the recipe's file and a USB node with :030102:, before and after; a build check that the recipe writes the new name. Real hardware: a Huion 256c:006e tablet and the recipe.
- **Seen in:** Ran the udev model of tests/test_input_access.py with the lines that OpenTabletDriver v0.6.6.2's generate-rules.sh writes (hidraw and usb, TAG+="uaccess", no MODE) in 71-opentabletdriver.rules: 'USB node, TGOS rule False :030000:030102: access: True', 'TGOS rule True :030000:030102: access: False', 'TGOS rule True :030000: access: True'. With the same lines also in a file 72-zz-...: True. Recipe: base usr/share/ublue-os/just/82-bazzite-apps.just:1174 and 1184. A published lsusb of 256c:006e (digimend-devel, March 2015) shows 'bInterfaceSubClass 1 Boot Interface Subclass, bInterfaceProtocol 2 Mouse'. HidSharp's LinuxHidDevice.cs GetDeviceString opens the USB node read-write, and OpenTabletDriver's Huion H640P configuration needs string 201 ('HUION_T173_...'). The same rule is in v0.1.10. docs/linux-annoyances.md:412 says only that OpenTabletDriver needs the way back, which covers hidraw nodes and does not name the recipe. No tablet was tried.

### PG-05 The update to 0.9 puts TGOS's module_blacklist=ryzen_smu behind a player's own module_blacklist=, so in Protected Gaming Mode the player's blocked driver loads again

medium, rare, shown by a run, new since 0.1.10

- **State:** repaired ([E-922](../fixes/missing-words/README.md), KI-553)
- **When:** A PC with 0.1.10 where the player added module_blacklist=nouveau (or i915, amdgpu, a Wi-Fi driver) with `rpm-ostree kargs`, because that driver freezes the PC. Then the update to 0.9.
- **What happens:** A PC with 0.1.10 has module_blacklist=nouveau (or another driver) added with rpm-ostree kargs. The update appends TGOS's own word behind it and logs it as an ordinary change; the kernel keeps only the last such word, so the player's driver is no longer refused in Protected Gaming Mode, while the General mode line keeps the player's word and loses TGOS's.
- **Smallest repair:** In tgos-update-kargs and after a bootc update, when the next start's line has an earlier module_blacklist= with other names, add those names as modprobe.blacklist= (or join them into the last word) and log it. Let K-6 name the earlier word as the one without effect and print the joined word.
- **Test:** UNIT: tests/test_update_kargs.py with module_blacklist=nouveau on the running entry, for both updaters; the player's name must still have effect. VM: two such words on one line, then read /sys/module/kernel/parameters/module_blacklist.
- **Seen in:** Ran the stand-in of tests/test_update_kargs.py in a copy, 0.1.10 words plus module_blacklist=nouveau, then `before`/`apply`: LINE ['module_blacklist=nouveau', 'module_blacklist=ryzen_smu'], and the model of bootc's own path gives the same line. The only log is '(5) ... changed on its boot entry as bootc would have done it (+proc_mem.force_override=ptrace, +module_blacklist=ryzen_smu)'. K-6 afterward: 'module_blacklist=ryzen_smu: the kernel keeps only the last module_blacklist= of its line, so it does not refuse nouveau - not counted'. Its remedy for a WARN is 'Remove the listed parameters' (src/tgos/policy/checks.py, K-6 block), which names TGOS's word. bootentries.general_options: kept ['module_blacklist=nouveau'], removed ['module_blacklist=ryzen_smu']. v0.1.10:data/protected-kargs.conf has no module_blacklist. D-243 (docs/decisions.md:6974, 6984) names only a second word that comes later, and build.sh step 6f repairs only Bazzite's own hid_sensor_hub. That the last word wins was read in D-243, not booted. Softened from high: the usual advice is modprobe.blacklist=, which is not affected and is the only form that the base's recipes use; General mode, the older version and the count of failed starts are ways back.

### PG-06 The switch from Bazzite turns the IOMMU on again on a PC where the player had switched it off, and does not say so

medium, rare, shown by a run, 0.1.10 has it

- **When:** A Bazzite PC with intel_iommu=off, iommu=pt or iommu.passthrough=1, set because the mainboard or a device fails with the IOMMU on. The player runs the switch tool and restarts.
- **What happens:** With intel_iommu=off on the Bazzite entry (also iommu=pt or iommu.passthrough=1, which are mostly there for passthrough and not as a workaround), TGOS's words come later on the line and win, and the tool names neither, also not with --dry-run. If the hardware fails with the IOMMU on, the first TGOS start hangs or lacks a device; Bazzite is still the second line of the boot menu, but there is no General entry yet at that start.
- **Smallest repair:** In look(), read `rpm-ostree kargs`; in plan(), add a note that lists intel_iommu=off, amd_iommu=off, iommu=off, iommu=pt and iommu.passthrough=1, says which ones TGOS overrides, and says that the second line of the boot menu is Bazzite if TGOS does not start. For the three 'off' words ask separately, as Bazzite's own tool refuses there.
- **Test:** UNIT: tests/test_switch_from_bazzite.py with a runner that answers `rpm-ostree kargs` with each word; the note must be there with --dry-run too. VM: lab/bazzite-switch-test.sh with intel_iommu=off set before the switch and a virtual Intel IOMMU; read /proc/cmdline and the kernel's DMAR lines afterward.
- **Seen in:** Ran main() of a copy of tools/switch-from-bazzite.py with stand-ins; `rpm-ostree kargs` would have answered 'rhgb quiet root=UUID=x rw intel_iommu=off'. --dry-run gave exit 0 with one note ('TGOS 45.20261221-tgos.0.1.10 will replace Bazzite 45.20261210.'), and the real run went on to 'Done. Restart the PC'. The list of its calls holds no `rpm-ostree kargs` at all. Read, not run: bootc puts TGOS's words behind the player's. In mainline drivers/iommu/intel/iommu.c intel_iommu_setup() a later 'on' overwrites 'off'; in pci-dma.c and iommu.c iommu.passthrough=0 comes after pt or passthrough=1 and wins; in amd/init.c 'off' only sets amd_iommu_disabled, so amd_iommu=off and iommu=off stay in force. Bazzite's own tool refuses this state: base usr/share/ublue-os/just/96-bazzite-anticheat.just:69-70 ('usually there because the hardware has trouble with the IOMMU on') and its refusal in kargs_action. kcmd.iommu_allowlist_violations() names each of the four words, so TGOS says NOT_MET after the start. Not covered: UP-34 is about the missing count of the first start, not about these words. Guide section 2.1 (docs/install-and-recovery.md:312-345) does not name them.

### PG-08 On a PC whose maker is 'GPD' the first start builds its own start files, so it fails the check until the person takes that back

medium, rare, shown by a run, 0.1.10 has it

- **When:** A PC whose firmware gives the maker's name 'GPD' (handhelds, also mini laptops). The person does nothing unusual.
- **What happens:** The firmware's maker name is GPD. The base's setup makes a swap file as large as the memory, runs `rpm-ostree initramfs --enable` and restarts; from then on K-10 fails and the parts of TGOS's own initramfs (memory guard, early raw I/O lock, pin, panic restart) are missing, until the person follows the printed advice `rpm-ostree initramfs --disable`.
- **Smallest repair:** Let build.sh replace needs-hibernation by a program that says no (or take the branch out), and stop the build when another script of the base calls `rpm-ostree initramfs`. Offer PCs that have it already the way back, as luks-enable-tpm2-autounlock does.
- **Test:** UNIT: the setup script after the build step with stand-ins for the firmware's name and rpm-ostree, expecting no call. VM: SMBIOS sys_vendor=GPD, first start, then K-10 passes.
- **Seen in:** Run: the branch of base usr/libexec/bazzite-hardware-setup with needs-hibernation and bazzite-enable-hibernation and stand-ins for the commands, sys_vendor=GPD: 'CALL mkswap --file -L SWAPFILE --size 16G', 'CALL rpm-ostree initramfs --enable', 'CALL reboot'; the second start calls neither again. module-setup.sh check() returns 255 (only when asked), and no file in the base's or TGOS's dracut.conf.d asks for tgos-pin. image/build/build.sh:174-182 changes only the Framework word in that script, and rollback-check.py:30 (COMMAND) does not look for `rpm-ostree initramfs`. Corrections: 'never passes' is too strong, because the marker /etc/bazzite/hibernation_enabled keeps the setup from doing it again, so the dashboard's advice (src/tgos/dashboard/simple.py:164-168) helps for good; the swap file and the line in /etc/fstab stay. It fails closed (KI-135). GPD's handhelds are listed as not supported (docs/install-and-recovery.md:89), its mini laptops are not excluded. Partly recorded already, as read and not run and without a fix: evidence/fixes/hands-on/honest-machines.md:291, which names the refusal of `bootc upgrade` and the useless hibernation, not K-10. The build of v0.1.10 does not remove the branch either; the base of v0.1.10 itself was not unpacked here.

### PG-09 A new kernel can drop single kernel guards, and the image build does not notice

medium, rare, shown by a run, new since 0.1.10

- **State:** repaired ([E-926](../fixes/names-in-the-base/README.md), KI-558): the build stops
- **When:** The base brings a kernel in which one of the hooks of the six guards has other arguments or is gone, or a member of a kernel structure (for example skc_net) has another name.
- **What happens:** With a kernel whose hook or structure member has changed, the image builds, one to several of the six guards are missing at the start, and the unit stands as failed with the reason in the journal. The VM case kernel-parts-that-no-game-needs finds it, but docs/build-and-test.md:996 names it beside the release run, and builds on GitHub start no VM; D-264 and the record say more than the build does.
- **Smallest repair:** In the build, after memory-guard.py has read the types, call every entry of tgos-kernel-guards' GUARDS with everything closed (hook, arguments, assemble) and stop on any error. It took about 3 seconds and 209 MB in all here.
- **Test:** UNIT: that step with the made-up types of tests/test_kernel_guards.py: one missing hook, one other number of arguments and one missing member must each stop it. Once with the real vmlinuz in the image build.
- **Seen in:** Took the types out of the base's vmlinuz 7.3.9 with memory-guard.py's types_of() and assembled every entry of GUARDS: 'real -> 6 of 6 fit'; 'skc_net renamed -> 4 of 6 fit; traffic: KeyError, options: KeyError | memory-guard.py: ok'; 'perf hook gone -> 5 of 6 fit | memory-guard.py: ok'; 'socket_create hook gone -> 5 of 6 fit | memory-guard.py: ok'. The build looks only at three config lines (image/build/build.sh, 'for c in /usr/lib/modules/*/config', and test_the_build_stops_at_a_kernel_that_cannot_have_the_guards). memory-guard.py stops the build only for types that its own four guards need, or for an unknown kind of entry. On the PC the unit then ends with 1 and the journal says which part is open (tests/test_kernel_guards.py, test_when_it_does_not_work_it_says_so_and_the_others_go_in).

### PG-10 A later systemd or KDE that renames what tgos-screen-open reads would make an open PC count as locked, and neither the build nor the steps for a new base would notice

medium, rare, shown by a run, new since 0.1.10

- **State:** repaired ([E-926](../fixes/names-in-the-base/README.md), KI-559): the build stops when a name is gone; a new class of session shows only in the VM case `a-usb-device-waits-until-the-pc-is-unlocked`
- **When:** A later systemd leaves out the property LockedHint or gives sessions a new class, or KDE renames the program of its lock screen, or the person uses another desktop whose locker never sets the hint.
- **What happens:** Only after a change of the base: without LockedHint or with a new session class, new devices and SD cards wait at an open desktop, with a line in the journal only. The reverse (a locked PC counts as open) needs a renamed lock program and also a restarted logind, or another desktop that the owner added and whose locker sets no hint.
- **Smallest repair:** Let build.sh stop when systemd-logind no longer has the word LockedHint, or libKScreenLocker no longer has SetLockedHint and kscreenlocker_greet. Add the case a-usb-device-waits-until-the-pc-is-unlocked to the steps for a new base.
- **Test:** UNIT: the build check on a copy of the base's two files with the words changed must stop. VM: a-usb-device-waits-until-the-pc-is-unlocked on each new base.
- **Seen in:** Ran tgos-screen-open with stand-ins for loginctl and pgrep: 'open pc, LockedHint absent -> exit 1', 'open pc, new class -> exit 1', 'locked, hint lost, locker renamed -> exit 0', 'locked, hint lost, locker today -> exit 1'. tgos-devices-while-locked closes when the program says no after the first minute (nothing_waits() in watch()). The build asks only 'type loginctl pgrep gdbus' (image/build/build.sh:250). Nothing is wrong today: the base's logind has LockedHint, its libKScreenLocker 6.8.4 has SetLockedHint and the path kscreenlocker_greet, and plasma.desktop is the only session. The VM cases with a locked PC (lab/edge-cases.py:3343, 3424, 3577, 4272) would notice a change, but none is marked p0, and the steps for a new base (docs/build-and-test.md, 'Changing the base' and 'A version that only brings a newer kernel') do not name them. Not in v0.1.10: git show says the file does not exist there.

### PG-12 A Wi-Fi or Bluetooth stick that first shows itself as a CD drive stays off after a sleep until the PC is unlocked

medium, rare, shown by a run, new since 0.1.10

- **When:** A USB stick that first shows itself as a CD drive and is switched by usb_modeswitch (Realtek 0bda:1a2b, then for example 0bda:c820), plugged in since the start. The USB port loses its power during a sleep, and the PC wakes up at the lock screen. Probably the same for devices that load their firmware and return under other numbers (not looked at).
- **What happens:** If such a stick was plugged in since the start and its port loses power in the sleep, it comes back at the lock screen in its first form, which the program never saw, and waits, so usb_modeswitch cannot switch it. After the unlocking it works by itself; until then the PC has no network over it, and a keyboard that needs its Bluetooth cannot type the password, so another USB keyboard or a restart is needed.
- **Smallest repair:** When a new part of kind 08 is at a port whose known device had other numbers, and its idVendor:idProduct is on usb_modeswitch's list (usr/share/usb_modeswitch or the rule), let it in; or keep in the unlocked state the numbers that udev saw at that port earlier in the same start.
- **Test:** UNIT: the Kernel stand-in as above, with a second check that another disk at that port still waits and that 0bda:1a2b at a port without a known stick still waits. Real hardware: such a stick in a PC that cuts USB power in sleep; `journalctl -u tgos-devices-while-locked` after the wake-up.
- **Seen in:** Ran the real Door class with the Kernel stand-in of tests/test_devices_while_locked.py. Known form ('e0','e0','ff') 0bda:c820, close, pull, then 0bda:1a2b as a disk at the same port: '1-4:1.0 (kind 08, 0bda:1a2b) waits until the PC is unlocked', authorized 0, held ['1-4:1.0']. Control run: when the program had seen the first form while the screen was open (stick plugged in after the start), it prints 'here before, and works: 1-4:1.0'. The rule is in the base (40-usb_modeswitch.rules:417). usb_modeswitch claims the interface through libusb, and usb_driver_claim_interface() in drivers/usb/core/driver.c rejects an interface that is not authorized. That a real stick falls back to its first form at a wake-up was not seen. The record evidence/fixes/usb-while-locked/README.md has the sleep table and only names a device that changes its number during a firmware update.

### PG-13 When the kernel guards or the protection of the locked PC fail to start, only the journal says so

medium, rare, shown by a run, new since 0.1.10

- **State:** repaired ([E-924](../fixes/guards-off/README.md), KI-555)
- **When:** tgos-kernel-guards fails (types do not fit, lsm= without bpf, no memory, its limit of 30 s on an overloaded start) or is masked. Or tgos-devices-while-locked was masked with the help page's line and forgotten, or fails at every start. Or a part was opened in /etc/tgos and forgotten.
- **What happens:** tgos-kernel-guards fails, or tgos-devices-while-locked fails at every start: the dashboard, `tgos status` and the notices stay as they were, and the guards are not tried again before the next start. A unit that somebody masked, or a part opened in /etc/tgos, does show as a changed setting in K-14 on a Protected start, but without saying which protection is off.
- **Smallest repair:** Let `tgos status` and the dashboard ask systemd for the state of the two units and show one line, not counted, when one is masked, failed or still activating a minute after the start.
- **Test:** UNIT: the collector with a stand-in systemctl that says failed, masked and activating. VM: mask each unit, make the guards fail with a wrong type file, then read `tgos status` and the dashboard.
- **Seen in:** Ran main() of tgos-kernel-guards in a copy with stand-ins and no bpf() call: 'no guard is in, and every program reaches what they would close: ValueError ...', exit 1, for lsm= without bpf and for types that do not fit. `grep kernel.guards|devices.while.locked` over src/ finds nothing. The unit has no Restart= and no OnFailure=. PM2_UNITS (checks.py:555) names only the hardening and sysctl units, and simple.py's part Protected Gaming Mode rests on PM-2. Overdrawn in three points: K-5 fails when bpf is not active (checks.py:1838-1872). K-14 of 0.9 notices a masked unit and an opened part: kind_of() of tgos-read-settings.sh gave 'switches' for /etc/systemd/system/tgos-kernel-guards.service and tgos-devices-while-locked.service, and 'rights' for /etc/tgos/programs-may-use-network-tools; `sudo tgos status` prints the names, and the dashboard says that settings differ. The build stops at a kernel without the needed settings (build.sh:294-298). D-264 and D-371 decide that the reason goes to the journal.

### PG-16 General mode takes intel_iommu=on away, so on most Intel PCs the graphics passthrough that the document sends there cannot work

medium, rare, shown by a run, 0.1.10 has it

- **When:** An Intel PC that hands a graphics card to a virtual machine. The document names General mode for this.
- **What happens:** On an Intel PC with vfio_pci.ids= the General line keeps the vfio words and loses intel_iommu=on, also one that the player added. The kernel then leaves VT-d off, unless the firmware asks for it as some laptops with Thunderbolt do, and a virtual machine with a passed-through card has no IOMMU group to use.
- **Smallest repair:** Keep intel_iommu=on in general_options(), at least when a vfio word is on the line. Until then the table's cell should say that General mode on Intel also needs `intel_iommu=on,sm_on` or a similar word of the owner's own, or name Protected Gaming Mode without iommu=pt only.
- **Test:** UNIT: general_options with vfio words and intel_iommu=on. VM with QEMU's intel-iommu: count /sys/kernel/iommu_groups in both modes.
- **Seen in:** Ran general_options() with the canonical list. In: '... intel_iommu=on ... vfio_pci.ids=10de:2684,10de:22ba'. Out: 'root=UUID=1 rw quiet vfio_pci.ids=10de:2684,10de:22ba tgos.mode=general'. An intel_iommu=on added a second time goes too, while intel_iommu=on,sm_on stays (bootentries.py matches() compares whole words). The base's kernel config: '# CONFIG_INTEL_IOMMU_DEFAULT_ON is not set'. The base's own 96-bazzite-anticheat.just:128-129 keeps intel_iommu=on for VFIO setups. docs/protected-gaming-mode.md:173 says: 'Leave out iommu=pt, or use General mode'. v0.1.10 has the same matches(), general_options() and document line. Overdrawn: General mode is not the only mode that the document gives; Protected Gaming Mode without iommu=pt is the first one and keeps the IOMMU on. No virtual machine was started.

### PG-18 A profiler's own advice (sysctl kernel.perf_event_paranoid) opens nothing in 0.9 and makes PM-2 fail until it is put back

low, now and then, shown by a run, new since 0.1.10

- **When:** Protected Gaming Mode in 0.9. The player does what the tool prints: `sudo sysctl kernel.perf_event_paranoid=1` (or -1), or kernel.yama.ptrace_scope=0.
- **What happens:** The guard refuses the counters whatever the setting says, so the tool still fails, and the changed value fails PM-2 until tgos-protected-sysctl.service or the PC is restarted. PM-2 names the setting and prints that command; the help page's row for profilers does not say that the tool's advice does not work here.
- **Smallest repair:** Add one sentence to the profiler row of docs/when-something-goes-wrong.md: the setting that the tool names changes nothing in TGOS and makes the security check fail; `sudo systemctl restart tgos-protected-sysctl.service` puts it back.
- **Test:** UNIT: a text check that the row names perf_event_paranoid and the way back. VM: `perf stat true`, the sysctl to 1, `perf stat true` again, `tgos status` (PM-2 fails and names it), the restart of the service, `tgos status` again.
- **Seen in:** Ran sysctl_drift() on the protected line: kernel/perf_event_paranoid -1, 1 and 3, and kernel/yama/ptrace_scope 0, each give one drift, for example [('kernel/perf_event_paranoid', '2', '1')], and src/tgos/policy/checks.py:682-687 makes each a PM-2 failure. The guard's half was read: perf() in tgos-kernel-guards looks only at the program's rights, and kernel/events/core.c asks security_perf_event_open(PERF_SECURITY_OPEN) before it looks at the paranoid value. Overdrawn: PM-2 names the setting, both values and the repair. Its text is 'sysctl.kernel.perf_event_paranoid: measured 2, running 1 - changed after boot', and _pm2_remediation() printed 'Restore the measured sysctl values: sudo systemctl restart tgos-protected-sysctl.service, or reboot.' docs/protected-gaming-mode.md:114-116 says the same, and docs/when-something-goes-wrong.md has the way that works for profilers ('put `sudo` before it', programs-may-use-perf) and for debuggers. Only the warning about the tool's own advice is missing there. v0.1.10 fails PM-2 in the same way, but has no such guard, so there the setting does open something.

### PG-19 `sensors-detect` finds no mainboard chip in Protected Gaming Mode, and no text says to run it once in General mode

low, now and then, shown by a run, 0.1.10 has it

- **When:** A desktop PC whose monitoring chip the kernel does not find by itself. The player runs `sudo sensors-detect`.
- **What happens:** The lockdown refuses /dev/port, so the tool passes over the chips on the mainboard and reports none, or only the processor's own sensor. The one hint is the line '/dev/port: Operation not permitted' in its output.
- **Smallest repair:** Add one row to the table in section 3 of docs/protected-gaming-mode.md and to the help page: run `sudo sensors-detect` once in General mode. Try first that the driver it names then also loads in Protected Gaming Mode.
- **Test:** VM: `sudo sensors-detect --auto` in both modes, compare the lines about /dev/port. Real hardware: a mainboard with a Nuvoton or ITE chip, once in General mode, then the readings in Protected Gaming Mode.
- **Seen in:** Ran the base's sensors-detect 3.6.0 with --auto, a made-up Ryzen 7 7800X3D in /proc/cpuinfo and no /dev/port, which takes the same branch as a refused open: three times '/dev/port: No such file or directory' (under lockdown it prints the kernel's reason there), then the Super I/O, IPMI and ISA parts are empty, and 'Sorry, no sensors were detected.' Not run under a real lockdown. The final sentence is not general: on an Intel processor the tool finds coretemp and names only that; its list for AMD's family 19h has one PCI number (1653). docs/protected-gaming-mode.md:87 lists /dev/port as blocked, but neither its table nor the help page names this tool. nct6775 and it87 are in the base, and nct6687 is loaded at every start.

### PG-21 A refusal by a closed module or a guard names TGOS nowhere, and a mistyped file name in /etc/tgos is ignored without a word

low, now and then, shown by a run, 0.1.10 has it

- **When:** An honest program meets a closed module or a guard: an IPsec VPN, a container tool, a profiler, a virtual CD drive, a program that uses AF_ALG.
- **What happens:** A program that needs a closed part shows only the kernel's general error, and the person has to find the help page by the symptom. What is closed stands in the journal of tgos-kernel-guards.service, not in a command or page of TGOS, and a file such as programs-may-use-prof changes nothing and is not mentioned.
- **Smallest repair:** Have tgos-kernel-guards print a line for each /etc/tgos/programs-may-use-* that it does not know (leaving out the-mainboard-bus), with the names that exist. Later, one list of closed and opened parts in `tgos status` or on the page Problems.
- **Test:** UNIT: a wrong name in the folder gives a line that names it and the known names; the mainboard's file gives none. VM: touch a wrong name, restart the service, read its journal.
- **Seen in:** Ran main() of tgos-kernel-guards through the test's stand-in with /etc/tgos/programs-may-use-prof, -crypto and -firewal: exit 0, stderr empty, all six guards in, and no word about the three names. The guards only return an error number (tgos-kernel-guards, last(), sockets()), and the closed modules are plain blacklist lines (tgos-closed-ipsec.conf). Partly handled: the same run prints one line for each guard into the journal ('perf: closed for programs without root: perf', or 'left open, as /etc/tgos says'), and docs/when-something-goes-wrong.md:213-246 lists the symptoms with the programs' own words and the line that opens each part. In v0.1.10 the closed modules exist (three files), the guards and this section of the help page do not.

### PG-23 A rule that keyboard tools ask for (MODE="0666" for every hidraw node) makes keystrokes readable to every program again, and only K-14 hints at it

low, now and then, shown by a run, 0.1.10 has it

- **When:** A rule in /etc/udev/rules.d with MODE="0666" for hidraw nodes. Set-up guides of keyboard tools are remembered to give such rules; this was not looked up.
- **What happens:** An administrator adds the rule that the keyboard tool VIA asks for on Linux. TGOS's rule 72 only takes tags away and sets no mode, so the hidraw node of every keyboard is open to every account, and no text of TGOS says so.
- **Smallest repair:** Add a line to docs/linux-annoyances.md with a rule for the tool's one device (TAG+="uaccess" in a file between 72 and 73) in place of MODE="0666". Optionally let the page Problems name a hidraw node that declares keys and is open to everybody.
- **Test:** UNIT: the udev model with this rule must give mode 0666 today. VM: a USB keyboard and this rule, then the rights of /dev/hidraw* and what TGOS shows.
- **Seen in:** Ran the udev model of tests/test_input_access.py with KERNEL=="hidraw*", SUBSYSTEM=="hidraw", MODE="0666", TAG+="uaccess" and a node whose descriptor declares a keyboard: 'PG23 92-viia.rules ... ACL False mode 0666', and the same with the name 50-via.rules. The rule is no longer only remembered: github.com/the-via/app issue 292 quotes exactly this line as the one that VIA insists on. image/build/udev-check.py judges the image only. In the version being built K-14 (src/tgos/policy/checks.py:1068-1118) lists the changed file by name after a protected start, not what it does; v0.1.10 has no K-14. Softened to low: root adds the rule on purpose, and nothing is off by itself.

### PG-39 For podman's networks the help page opens all network tools, although programs-may-use-firewall is enough

low, now and then, shown by a run, new since 0.1.10

- **When:** Protected Gaming Mode in 0.9, a Podman network, the error 'netavark: nftables error'.
- **What happens:** A player who follows the help for 'netavark: nftables error' also opens raw packets, traffic control, IPsec, tunnel routes, NFQUEUE and the loading of rare network modules to programs in user namespaces, in both modes. The narrower file exists and is documented nowhere.
- **Smallest repair:** Give the netavark error a row of its own with programs-may-use-firewall, and name that part in the head of tgos-kernel-guards.
- **Test:** UNIT: the head names firewall, and that file alone leaves traffic, modules and options closed. VM, Protected Gaming Mode: only that file, then `podman network create` and a container on it work, and tcpdump in a container is still refused.
- **Seen in:** docs/when-something-goes-wrong.md:238 answers 'netavark: nftables error' in Protected Gaming Mode with programs-may-use-network-tools. tgos-kernel-guards:335-337 also knows programs-may-use-firewall, which its head does not name (the test test_the_program_says_how_to_open_each_part leaves it out on purpose). Ran main() with only that file, in protected mode: 'sockets: closed for programs without root: crypto-sockets, mptcp, network-tools', with traffic, modules and options still closed. That is the set that General Mode has, and there a container on a network made by podman works with the guards in (VM case kernel-parts-that-no-game-needs, 27 of 27, evidence/fixes/kernel-guards/README.md). The single file itself was not tried in a VM.

### PG-14 A few old keyboards with a faulty description do not work, or lose Ctrl, Alt and AltGr, at the locked PC

low, rare, read in the code, new since 0.1.10

- **When:** A keyboard whose own kernel driver repairs its faulty description is plugged in at the locked PC, or a known one comes back while another new keyboard or mouse has set the switch: SiGma Micro 1c4f:0059, Topre Realforce R2 and R3S, Semitek 1ea7:0907, Holtek 04d9:a055, Ortek 05a4:1700, 2000 and 8003.
- **What happens:** Such a keyboard comes as a new device while the PC is locked and gets only hid-generic, which does not repair its description. Ortek 05a4:1700, 2000 and 8003 then probably type nothing; SiGma Micro 1c4f:0059 turns every modifier into the left Shift, so capitals work and AltGr signs do not. After a restart with it plugged in it works.
- **Smallest repair:** Name the limit in D-273 or its record; the help page already gives the restart. A list of allowed drivers is not worth it for these models.
- **Test:** Small VM: a uhid keyboard with the numbers and the description of 05a4:2000 and of 1c4f:0059, with hid-generic and with its own driver, pressing a letter, Shift and AltGr.
- **Seen in:** Read in Linux v7.3 and in the patches' own texts; nothing was run. Refuted for most of the list: the patch for Topre says that the wrong interface reports only 'when there are more than 6 keys held at a time' (lkml.iu.edu/hypermail/linux/kernel/2209.1/03578.html; the one for R3S has the title 'Fix n-key rollover'), and the patch for Semitek says that interface 0 is the standard keyboard and only keys beyond the sixth are lost (.../2102.0/08931.html). So a password can be typed on both. SiGma Micro: 'all the modifier keys mapped to Shift_L' (.../2112.3/03347.html), so Shift works. Ortek: hid-ortek.c raises a logical maximum of 1, and kernel bug 14787 is called 'Keyboard does not work'. Holtek 04d9:a055: hid-holtek-kbd.c speaks of the consumer keys and the lamps; whether letters fail is not known. The aliases are in the base's modules.alias. Handled in part: docs/when-something-goes-wrong.md:234 already says 'if a new one does not, wait half a minute, or restart the PC with it plugged in'. v0.1.10 does not have the program.

### PG-15 At a text console new USB devices and cards wait while the same person's desktop is still locked

low, rare, shown by a run, new since 0.1.10

- **When:** The desktop is locked and does not come back. The same person logs in at Ctrl+Alt+F3 and plugs in a stick, a network adapter, a phone or an SD card.
- **What happens:** The desktop is locked and does not come back, and the same person logs in at Ctrl+Alt+F3 and plugs in a stick or a network adapter: it stays off and the console says nothing. Files on the disk are not lost by a restart, and unsaved work in the desktop's programs cannot be reached from the console anyway, so the loss in the claim is overdrawn.
- **Smallest repair:** Ask logind for the session's Type too, and skip the search for the lock program when the active session is a tty: whoever is there has logged in. A test by cgroup may not work, because KWin runs as a unit of the user's systemd (plasma-kwin_wayland.service) and not in the login session.
- **Test:** UNIT: tgos-screen-open with a stand-in loginctl (Type=tty and Type=wayland) and a process of that name. VM: lock the desktop, log in at tty3, plug in a disk, go back to the locked desktop and plug in another one.
- **Seen in:** Ran the real tgos-screen-open with a stand-in loginctl (an active session of class user, LockedHint=no) and a running process named kscreenlocker_greet: 'no lock program: exit 0', 'same person, active session is the text console, lock program of the desktop: exit 1', 'another person: exit 0'. evidence/fixes/card-when-unlocked/README.md:36 already names the rule for cards ('A person with two sessions of which one is locked waits in the other one too, until both are open'); the USB record and the help page do not. The program is not in v0.1.10.

### PG-17 In an older version that was started from the boot menu, the mode buttons restart into the version that is first in the menu, and the question does not say so

low, rare, shown by a run, 0.1.10 has it

- **When:** The newest version is faulty, so the player starts the older one from the boot menu, then uses the dashboard's button or `tgos mode general`.
- **What happens:** The player starts the older version for one start and then chooses General mode there. The choice is always tgos-general-0, the first version's line, so the newer version starts; any normal restart would also lead to the newer version.
- **Smallest repair:** When the running deployment is not the first one, let the question say which version will start, or choose the General line of the running version.
- **Test:** UNIT: tests/test_mode.py with two versions and a running command line whose ostree= names the second one.
- **Seen in:** Ran md.select('general') with two versions while the running line names the second one: 'next boot (once): tgos-general-0 = TGOS 45.20261125-tgos.0.1.0 (ostree:0) - General (developer) mode'. src/tgos/mode.py:251 is fixed to index 0 (v0.1.10: line 211). The dashboard's question (src/tgos/dashboard/app.py on_mode) names no version. Softened: docs/protected-gaming-mode.md:282 says that tgos-general-0 is the default version's; the command prints '(ostree:0)'; docs/protected-gaming-mode.md section 6 calls a start of ostree:1 one 'for one boot' and gives `ujust tgos-updates back` for staying, after which the buttons lead to the right version.

### PG-20 The pages for players do not say that ryzen_smu is no longer loaded by itself in General mode

low, rare, read in the code, new since 0.1.10

- **When:** An AMD PC whose owner uses ryzenadj in General mode on 0.1.10. Then the update to 0.9.
- **What happens:** An owner of an AMD PC uses a tool that needs the driver ryzen_smu in General mode, and updates from 0.1.10. The driver is not loaded anymore, and only the file in modprobe.d and the records say how to load it. ryzenadj itself falls back to another way there, so setting limits probably still works.
- **Smallest repair:** Add `sudo modprobe ryzen_smu`, and the empty file for good, to the row 'Undervolt / set TDP' in docs/protected-gaming-mode.md and to the help page's table.
- **Test:** UNIT: each file tgos-closed-*.conf has a row on the help page. Real AMD PC in General mode: `sudo ryzenadj -i` and one harmless limit, without and with the driver.
- **Seen in:** image/files/usr/lib/modprobe.d/tgos-closed-hardware-access.conf:1-9 (not in v0.1.10: git ls-tree lists only three tgos-closed files) and D-243 name the way; docs/protected-gaming-mode.md:170, docs/install-and-recovery.md:468 and the table of docs/when-something-goes-wrong.md:217-246 do not (grep for ryzen_smu and ryzenadj). Correction, read in RyzenAdj's source (lib/linux/osdep_linux.c, osdep_linux_mem.c) and in the strings of the base's usr/bin/ryzenadj: without the driver it prints 'no compatible ryzen_smu kernel module found, fallback to /dev/mem' and writes the registers through the PCI configuration space, which only the lockdown refuses (Linux v7.3 drivers/pci/pci-sysfs.c:792) and General mode has none; for a failed table of measurements it says 'this does not affect adjustments because it is only needed for monitoring'. So 'the tool fails' is not shown and is likely wrong for setting values; other tools that read /sys/kernel/ryzen_smu_drv directly do fail. Not tried on an AMD PC.

### PG-22 A copy of a tgos-closed list made to open one module also leaves open what later versions add to that list

low, rare, shown by a run, 0.1.10 has it

- **When:** The player made a copy of a tgos-closed list in /etc/modprobe.d with one line taken out, as the file's own head says, or an empty file of that name. Then updates make TGOS's list longer.
- **What happens:** The owner copied a list to /etc/modprobe.d and took one line out, as its head says; a later version makes TGOS's own list longer. The copy hides the longer list for good, so the added modules can be loaded again, and only K-14 (shown, not counted) names the file, not what is open. In dev the kernel guards still keep most of the added ones from programs without root.
- **Smallest repair:** Put new modules of a later version into a new file name instead of an existing one, or compare the owner's copy with TGOS's list at the start and name on the page Problems what is missing in the copy.
- **Test:** UNIT: a temporary root with the 0.1.9 copy in etc/modprobe.d and today's list, read by config() of modules-check.py.
- **Seen in:** Ran config() of image/build/modules-check.py on a root with today's lists and the 0.1.9 copy (without sctp) in /etc/modprobe.d: 'closed with the image's own files: 160 ; with the old copy in /etc: 117'. v0.1.9 has 6 lines in tgos-closed-protocols.conf, v0.1.10 and dev have 48. Overdrawn for dev: with the base's modules.alias, 29 of the 43 are asked for only by names (net-pf-*, rtnl-link-*) that the guard 'modules' of tgos-kernel-guards refuses to programs without root (D-341); left are for example the nf_conntrack helpers, xt_ipvs, can_bcm, can_isotp, can_j1939, mpls_iptunnel, l2tp_eth. v0.1.10 has no such guard. The file's head says that the copy counts and TGOS's file does not. 0.1.9 (2026-12-22) and 0.1.10 (2026-12-23) are one day apart, so few such copies exist. K-14 only counts changed settings and names files.

### PG-24 If a later kernel or SELinux policy refuses the USB switches, the journal still says that new devices wait

low, rare, shown by a run, new since 0.1.10

- **When:** A change of the kernel or of the SELinux policy drops, renames or refuses interface_authorized_default, authorized, drivers_autoprobe, hid.ignore_special_drivers or events_dfl_poll_msecs.
- **What happens:** tgos-devices-while-locked never looks at the answer of write(), so when both USB switches fail together a new disk has its driver although the journal says that it waits, and the unit stays active. When one of the two still works, new disks are held; when only `authorized` fails, a new keyboard stays dead at the lock screen.
- **Smallest repair:** After the write in look(), read driver(i) and `authorized` back and print an error in place of 'waits' when the part still has a driver; in close(), print an error when interface_authorized_default does not read 0. A build check for the parameter names in modules.builtin.modinfo is a cheap second step.
- **Test:** UNIT: the Kernel stand-in with write() returning False for each name in turn and for both; the journal must not say 'waits' for a part that has a driver. The VM case above stays the check against the real kernel.
- **Seen in:** Ran Door with the Kernel stand-in and a write() that returns False for chosen names. Both interface_authorized_default and authorized refused: the journal says '1-3:1.0 (kind 08, 1234:0001) waits until the PC is unlocked', while drivers are {'1-3:1.0': 'usb-storage', ...}. Only interface_authorized_default refused: the disk has no driver, because look() also writes authorized=0, so the claim fails there. Only authorized refused: the disk really waits, but a new keyboard is held too ('1-5:1.0 (kind 03 ...) waits', no driver). Only ignore_special_drivers refused: the keyboard gets 'special' without a message. No caller checks write() for these switches, and image/build has none of the names (grep). What catches it: the VM case a-usb-device-waits-until-the-pc-is-unlocked looks at the drivers themselves, and row 12.4 of docs/release-criteria-0.9.md is P0. Those names are a documented interface of the kernel, and the base's kernel passes that case. No kernel or policy that refuses them was found.

### PG-25 When its note in /run cannot be written, the locked PC holds nothing back, or keeps waiting devices off after the unlocking

low, rare, shown by a run, new since 0.1.10

- **When:** /run is full, or its folder cannot be written, when the screen is locked.
- **What happens:** /run is full at the locking: the program ends before it closes the switches, starts again and leaves the PC open, for as long as the note cannot be written. /run is full at the unlocking: what waited stays without a driver. Only root's programs fill /run, and logind and udev need room there too, so the PC has other trouble then.
- **Smallest repair:** In close() set the switches first and save after that, and in both close() and open() go on with one line in the journal when save() fails.
- **Test:** UNIT: the note's .new file as a link to /dev/full; after close() the default must be 0, and after open() every part must have its driver. VM: a full /run, lock, plug in a disk.
- **Seen in:** Ran the real Door class with the kernel stand-in of tests/test_devices_while_locked.py and the note's .new file as a link to /dev/full. close(): '[Errno 28] No space left on device', interface_authorized_default stays 1, a disk plugged in afterward gets usb-storage, and no state file exists, so a new run starts with load() False, takes everything present as known and begins a new open minute. open(): the same error, the default goes to 1, but what waited has no driver, also after three more runs of open(). Code: save() before look() in close(), save() before let_in() in open(). The project's tests cover a full /run only for a keyboard at a look (test_a_keyboard_has_the_plain_driver_also_after_a_note_that_could_not_be_written).

### PG-26 With kernel.yama.ptrace_scope = 3 in /etc/sysctl.d every protected start fails PM-2, and the advice cannot help

low, rare, shown by a run, 0.1.10 has it

- **When:** A file in /etc/sysctl.d with kernel.yama.ptrace_scope = 3, as hardening guides give it, and a protected start.
- **What happens:** The PC's owner has a file that sets the value 3, which the kernel does not lower again before the next start, and the file sets it at each start. PM-2 fails each time; the advice is to restart the service or the PC, and the plain view says that a program changed a setting after the start.
- **Smallest repair:** In _pm2_remediation(), when ptrace_scope runs at 3, say that a file in /etc/sysctl.d sets it at each start, and give `grep -rs ptrace_scope /etc/sysctl.d /etc/sysctl.conf` with the removal and a restart; add its plain words in simple.py.
- **Test:** UNIT: local_pm2(ptrace_scope=3) must not advise only a restart. VM: the file, two protected starts, then the advice followed.
- **Seen in:** Run with a copy of the tests' own PM-2 helper, ptrace_scope=3: 'fail not_met [PM-2]', detail 'measured 1, running 3 - changed after boot (e.g. `systemctl restart systemd-sysctl` re-applies sysctl.d over it)', advice 'sudo systemctl restart tgos-protected-sysctl.service, or reboot', plain view 'Restart the PC to set it back ... If this comes back, report it to TGOS.' Run: tgos-protected-sysctl with a stand-in that refuses the write: 'could not apply measured kernel.yama.ptrace_scope=1: [Errno 22] Invalid argument', exit 1, twice. The lock at 3 was read in Linux v7.3 security/yama/yama_lsm.c (yama_dointvec_minmax). Softer than claimed: it fails closed, the owner wrote the file, the detail names sysctl.d as a cause, and the plain view ends with 'report it'. The value 2, which other guides give, is put back to 1. The same advice and the same program are in v0.1.10 (git show v0.1.10:src/tgos/policy/checks.py:665); the program's comment there knows that 3 is locked, but not the case of a file that sets it at the start.

### PG-27 After switching from Bazzite the boot menu of the first start has no General mode line, and the recovery table says that it has

low, rare, read in the code, 0.1.10 has it

- **When:** The first start of TGOS after the switch tool hangs or stays black.
- **What happens:** If the very first start after the switch tool hangs, the menu shows for one second TGOS and the old Bazzite, without a General line. The old Bazzite is there and starts, so nothing has to be installed anew; only the recovery table and the help page name a line that is missing.
- **Smallest repair:** In the recovery table and on the help page add: right after switching from Bazzite, choose the line of Bazzite (tap an arrow key at once, the menu stays for one second). The switch tool's last lines could say the same.
- **Test:** UNIT: a test that the texts name this exception. VM: lab/bazzite-switch-test.sh, read /boot/grub2/custom.cfg before the first restart and take a picture of the menu.
- **Seen in:** tools/switch-from-bazzite.py writes only the update rule and the keys and runs `bootc switch` (lines 325-343; no custom.cfg in it, also in v0.1.10). The General lines are written by tgos-bootentries.service in a TGOS that runs (`tgos bootentries regenerate`); the 5 seconds are in that same block (src/tgos/bootentries.py:656-657), and the base's menu has 'set timeout=1' (usr/lib/bootupd/grub2-static/grub-static-pre.cfg:53). docs/install-and-recovery.md, section 2.1 step 4, says it rightly: the General entries 'are in the boot menu from the next start on'. The recovery table (line 730) says 'it is there from the very first start on', and the help page (step 3 of 'The PC hangs or the screen stays black') sends to that line without the exception.

### PG-28 After the versions were swapped and the PC lost its power before a clean shutdown, a General line picked by hand in the boot menu cannot start

low, rare, shown by a run, 0.1.10 has it

- **When:** The order of the versions was changed in the running system (`tgos-updates back`, `bootc rollback`, the automatic step back), and then the PC did not shut down cleanly.
- **What happens:** ostree has moved to the other boot number, and the General lines still name the old ostree= path until the next start or clean shutdown. Only a person who picks General in the menu at exactly that first start gets a start that cannot find its system; a restart into the default entry works and repairs the lines.
- **Smallest repair:** Run `tgos bootentries regenerate --quiet` also when /boot/loader changes (a path unit), which closes the gap between the change and the shutdown.
- **Test:** UNIT: swap boot.0 and boot.1 under the written lines. VM: `bootc rollback`, hard power-off, General from the menu, then a normal start.
- **Seen in:** Ran the system of tests/test_bootentries.py in a copy: General lines written, then the order changed as ostree does with another boot number (stand-in for ostree). 'STALE /ostree/boot.1/default/a1.../0 exists: False', the same for the second line, 'status up_to_date: False', then 'regenerate changed: True' and 'NEW /ostree/boot.0/... exists: True'. render_block() guards only the kernel file ('if [ -f ($root)... ]', bootentries.py about line 662). The lines are rewritten at a clean shutdown (tgos-bootentries-finalize.service, ExecStop), at each start (tgos-bootentries.service) and by select('general') before `ujust tgos-mode general` or the dashboard's button (mode.py:247). Units unchanged since v0.1.10. The claim 'both ways into the PC look broken' is wrong: the default entry is ostree's own and starts, and that one start repairs the General lines.

### PG-29 A choice of General mode that another system's start left unused comes true at a later start of TGOS

low, rare, shown by a run, 0.1.10 has it

- **When:** `tgos mode general` while another system is loaded next, or a start by a boot program that ignores GRUB's choice. TGOS is started again days later.
- **What happens:** `tgos mode general` is accepted without a warning while another system is loaded for the next start, and that system then starts. The choice stays in GRUB's environment; after the way back to TGOS the first start is protected and leaves it there, and the next one is General mode.
- **Smallest repair:** Let boot_sync also remove a tgos-general-* choice that it finds at the start of a protected boot (only in the boot-time run of tgos-bootentries.service) and log it. Let `general` give the same warning as `protected` when something else is loaded.
- **Test:** UNIT: tests/test_mode.py with next_entry set and a protected running line, and `general` with a staged note of another system. VM: choose General, switch to Bazzite, come back, start twice.
- **Seen in:** Ran in a copy: with a staged note of another system, 'PG29 general warning= "" {next_entry: tgos-general-0}', while 'protected' warns "What's loaded for the next start isn't Protected Gaming Mode". Whole chain: 'other system first: handler in custom.cfg: False grubenv {next_entry: tgos-general-0}', then in the protected start boot_sync gives [] , then 'handler: True {next_entry: tgos-general-0} next boot general'. Code: src/tgos/mode.py:176, 251, 300-311 (boot_sync acts only in a General start; tests/test_mode.py even asks for that: 'protected boot: leave the request alone'). v0.1.10 has the same boot_sync (line 260-263). Softened from medium: one start in the wrong mode, the status page says General mode, and one more restart ends it; no false verdict.

### PG-30 With tgos.mode=general added to the normal start, TGOS calls it General mode, all protections stay on, and the repair it names finds nothing to do

low, rare, shown by a run, 0.1.10 has it

- **When:** The PC works only in General mode, so the player adds tgos.mode=general with `rpm-ostree kargs`.
- **What happens:** A player who adds the marker word by hand gets a start with every protected parameter that TGOS shows as General mode. The status says that the settings are lost and names ujust tgos-restore-parameters, which finds nothing missing, so the player goes round in a circle; the General entry in the boot menu still works.
- **Smallest repair:** In not_protected(), when the default entry holds both marker words, say so and print `sudo rpm-ostree kargs --delete=tgos.mode=general`, then restart. No lasting General mode is needed for that.
- **Test:** UNIT: tests/test_mode.py with both marker words on the default entry; the note must name the delete command and not tgos-restore-parameters.
- **Seen in:** Ran the `system` stand-in of tests/test_bootentries.py with 'tgos.mode=general' added behind 'tgos.mode=protected'. status(): current 'general', next_boot "TGOS's normal start has lost its protection settings, so a restart wouldn't turn on Protected Gaming Mode. Run: ujust tgos-restore-parameters, then restart." `tgos mode protected` gives the same warning. The policy's reader: protected True, last 'general', no K-6 finding, so every protection stays on. tgos.mode=protected is on the line, so the recipe (60-custom.just:86-100, --append-if-missing with --unchanged-exit-77) ends in 'No protection setting is missing, so nothing was changed' (read, rpm-ostree not run). PM-1 says to restart, which also changes nothing. No document tells a player to add this word; the help page and the guide say that General mode is chosen anew at every start. v0.1.10 has the same order of words (mode_from_cmdline) and the same recipe.

### PG-31 The build does not check that the shipped kernel still knows each protected start parameter; for `efi=disable_early_pci_dma` no test does either

low, rare, shown by a run, 0.1.10 has it

- **When:** A new kernel drops or renames a parameter that TGOS sets, for example proc_mem.force_override, efi=disable_early_pci_dma or module_blacklist.
- **What happens:** If a new kernel dropped or renamed such a word, the build would go on, and the start entry would carry and measure a word that does nothing. Lab cases would notice it for module_blacklist and proc_mem.force_override, not for efi=disable_early_pci_dma.
- **Smallest repair:** In gen-kargs.py look for the names behind the words without a running check in the kernel's System.map (for example early_proc_mem_force_override and __param_module_blacklist) and for the text of the EFI word in the kernel file, and stop the build when one is missing.
- **Test:** UNIT: gen-kargs.py with a stand-in kernel folder that lacks one name must fail, and must pass with the real base's folder.
- **Seen in:** Ran gen-kargs.py on a copy of the base's kernel config without every CONFIG_PROC_MEM and CONFIG_EFI_DISABLE_PCI_DMA line: exit 0, and proc_mem.force_override=ptrace is in the output. It asks for CONFIG_BPF_LSM, CONFIG_SECURITY_LOCKDOWN_LSM and CONFIG_LSM only. Overdrawn: no known kernel lacks one of these words today, and the lab does look at two effects: lab/edge-cases.py:4348-4358 reads /sys/module/kernel/parameters/module_blacklist and sees ryzen_smu refused for root, and lab/memory-guard-vm.py with lab/guest/memory-guard-init.py:255 tries proc_mem.force_override. Lockdown, signature enforcement, the active LSMs and the sysctl values are also compared with the running kernel by K-2, K-3, K-5 and PM-2. For efi=disable_early_pci_dma only the word is checked (lab/release_judge.py:59).

### PG-32 The build does not notice when the next kernel names Yama's list differently; only the tests in the lab would

low, rare, shown by a run, new since 0.1.10

- **When:** The next kernel calls Yama's list of permissions something other than ptracer_relations, or adds an ending to the name.
- **What happens:** A later kernel has another name for ptracer_relations. The image builds, the memory guard is not put in at a protected start, and the PC says so: PM-2 fails. A release run would stop there, so it reaches people who follow the untested developer builds.
- **Smallest repair:** One line in build-initramfs.sh: stop unless /usr/lib/modules/$KVER/System.map has exactly one line that ends with ' ptracer_relations'.
- **Test:** UNIT: the build step with the real System.map, with the name changed, and with the name twice.
- **Seen in:** Run: yamas_list() cut out of image/build/memory-guard.c:42-58 and compiled, with a made-up kallsyms: 'ptracer_relations' gives the address, 'ptracer_relations.llvm.77' and 'yama_relations' give 0, for which put_in() ends with 'the kernel does not say where Yama's list is'. image/build/memory-guard.py uses a placeholder (LIST, line 28) and never looks for the name; no script in image/build reads System.map or kallsyms. Refuted for 'every PC' and 'all players at the same moment': a version is published only after the lab's run, a missing guard fails PM-2 there, and lab/edge-cases.py:3215 (memory-of-games) and :5827 ask for ';guard=on'. The loss is not silent. An added ending is unlikely now: the base's kernel is built with GCC and CONFIG_LTO_NONE=y, and its System.map has the exact name once. v0.1.10 has no such guard.

### PG-33 The memory guard lets Easy Anti-Cheat's service through by one fixed name, and no test notices when Epic changes it

low, rare, read in the code, new since 0.1.10

- **When:** The anti-cheat's service runs under a name other than easyanticheat_eos.service and reads the game from outside. The name is not published (D-346).
- **What happens:** Today the name fits. Should Epic rename the service, and should it read the game's memory from outside, which is not known, Protected Gaming Mode would refuse it, and TGOS would go on saying that the guard is on.
- **Smallest repair:** In the VM case that installs Epic's service, compare the installed service unit with SERVICE of memory-guard.py and fail when it differs. No counter is needed for that.
- **Test:** VM: windows-games-and-the-guard-of-the-memory with the added check on `systemctl list-unit-files`. UNIT: the judging of that output with another name. Whether the anti-cheat reads from outside needs a real game on real hardware.
- **Seen in:** image/build/memory-guard.py: SERVICE = b"easyanticheat_eos.service", compared letter by letter in attach(); nothing counts a refusal. The claim's reason is wrong: the name is known and was seen. The VM record evidence/fixes/memory-guard/vm/windows-programs-and-eac-service.txt:36 shows the unit that Epic's own setup installed under that name. What D-346 calls unpublished is whether the service reads the game's memory from outside at all. A service of root with another name is refused in the small VM (lab/guest/memory-guard-init.py:145, 'easyanticheat_eos.servicf'). The release case windows-games-and-the-guard-of-the-memory installs Epic's current service but judges only the two exit codes, not the name (lab/edge-cases.py:3249-3263).

### PG-34 If a later firewalld uses the rights .zone, .policy or .ipset, TGOS's rule does not ask for them, and the build notices it only when the new right has an own .info part

low, rare, shown by a run, new since 0.1.10

- **When:** A later firewalld gets separate rights such as .zone, .policy or .ipset. The base's own rule already says yes to them.
- **What happens:** Nothing is open today, because the shipped firewalld has no such rights. With a later one the base's rule would say yes to an administrator's programs; the build stops if the new right brings a new .info along, and stays green otherwise.
- **Smallest repair:** In 49-tgos-ask-first.rules ask for every action that begins with org.fedoraproject.FirewallD1. and does not end in .info; that also covers names that do not exist yet.
- **Test:** UNIT: polkit-check.py --root on a copy with one added action without .info must stop, or the rule run with the new names must answer auth_admin_keep.
- **Seen in:** Ran image/build/polkit-check.py --root on a copy of the base's polkit files with .zone, .policy and .ipset added to firewalld's .policy file. With actions that bring along nothing or only the known .config.info: exit 0. With firewalld's usual pattern, a right with its own .info part: exit 1, 'org.fedoraproject.FirewallD1.zone.info asks nobody for an administrator's password ... read what root does for it'. Ran the rules files with node for an administrator at the screen: 'config auth_admin_keep, direct auth_admin_keep, zone yes, policy yes, ipset yes'. The base's firewalld has only .all, .config, .direct, .policies and .info (config/dbus.py:37-45), so the three names in the base's rule lead nowhere today. v0.1.10 has no 49-tgos-ask-first.rules; there the base's yes counts for all (KI-266, repaired in dev).

### PG-35 If a later uupd words its commands differently, TGOS's question before the update is left out; the removal afterward still works

low, rare, shown by a run, new since 0.1.10

- **When:** A later uupd calls `bootc update`, `bootc --quiet upgrade` or `rpm-ostree update`, or asks for the status with other options.
- **What happens:** The two stand-in programs look for the first word `upgrade` and for one exact status command. With `bootc update`, `bootc --quiet upgrade` or `rpm-ostree update` an unwanted version is downloaded and removed again afterward, as before D-305, and with other status options uupd's daily warning about an old system comes back.
- **Smallest repair:** Let the two programs look for upgrade or update as the first word that is not an option. Let the build run the image's uupd once with recording stand-ins and compare the words it uses.
- **Test:** UNIT: each wording with stand-ins (tests/test_ask_first.py). Build step with the real uupd and recording stand-ins.
- **Seen in:** Ran copies of both programs with stand-ins: 'bootc upgrade -> ASKED', 'bootc upgrade --quiet -> ASKED', 'bootc update -> TOOL bootc update', 'bootc --quiet upgrade -> TOOL bootc --quiet upgrade', 'rpm-ostree update -> TOOL rpm-ostree update'; `status --json` keeps the timestamp that `status --format=json` loses. image/build/build.sh:238-239 already states this limit for the word `upgrade`: 'the version would be loaded and removed, as before D-305'. The step after the update (`tgos-failed-updates after`) does not depend on the words, and the VM case an-older-version-does-not-come-by-itself asserts both 'It was not loaded' and, with the question switched off, 'It was removed again', so a release run would notice the change. Softened from medium. The two programs are not in v0.1.10.

### PG-37 After a mouse nudge opens a fresh lock, or a lock without a password, new devices can wait up to 30 more seconds

low, rare, shown by a run, new since 0.1.10

- **When:** The timer locks the screen, and the mouse is moved within Plasma's 5 seconds, or no password is required.
- **What happens:** Plasma says 'not locked' before its lock program has ended, TGOS still finds the program, and looks again only after 30 seconds. A device that is plugged in within that time stays off until then, and a keyboard is named as one that came while the PC was locked.
- **Smallest repair:** When the door stays closed after news from logind, set `pause` to 1 and ask nothing_waits() again after 1, 2 and 4 seconds instead of only looking at the devices.
- **Test:** UNIT: watch() with a lock program that ends 0.25 s after the hint; it must open within 2 seconds. VM: the lock by the timer, a mouse move within 5 seconds, then plug in a disk.
- **Seen in:** Ran the real watch() with a stand-in clock. Lock program gone at the moment of the hint: opens at once. Gone 0.25 s, 0.9 s or 3 s after the hint: asked at 5.0 s 'False', next asked at 35.0 s 'True', so 30 s later. Source of kscreenlocker 6.8.4, the base's version: KSldApp::unlock() calls doUnlock(), which sets LockedHint=no, and only then terminates the lock program ('the process might take some time to exit; don't wait for that to happen'). This is only the way for the grace time or for a lock without a password. A password unlock (the greeter quits, then doUnlock) and `loginctl unlock-session` end the program first and are not affected. Any other news from logind shortens the wait. How long the real lock program needs to end was not measured.

### PG-38 Without a terminal, `ujust tgos-status`, `tgos-mode` and `tgos-restore-parameters` name the administrator's password and not the missing terminal

low, rare, shown by a run, new since 0.1.10

- **When:** An administrator runs `ujust tgos-status`, `ujust tgos-mode` or `ujust tgos-restore-parameters` without a terminal, for example `ssh PC ujust tgos-status`.
- **What happens:** An administrator runs one of them over ssh without a terminal, or in a script. pkexec writes its own line about the missing terminal and ends with 127; TGOS adds 'The system didn't allow it ... It needs the password of an administrator on this PC', which is true but does not say how to go on.
- **Smallest repair:** In the case 127, when there is no terminal ([[ ! -t 0 ]]), say 'Nobody could be asked for the password here. Over ssh use: ssh -t PC ujust tgos-status'.
- **Test:** UNIT: the recipes with a stand-in pkexec that exits 127, with and without a terminal.
- **Seen in:** Run: the body of the recipe tgos-status from image/files/usr/share/ublue-os/just/60-custom.just with a stand-in pkexec that prints the base's own message and exits 127, without a terminal: 'Error creating textual authentication agent: Error opening current controlling terminal ...' and then 'The system didn't allow it, so this PC wasn't checked. It needs the password of an administrator on this PC.' The real pkexec was not run; its message is in the strings of the base's usr/bin/pkexec. Softer than claimed: the cause stands in the line above, and the words do not say that the account is wrong. tgos-mainboard-bus uses `exec pkexec`, so only pkexec's line is seen. The dashboard tells the causes apart (src/tgos/dashboard/actions.py:118-120). In v0.1.10 the recipe has no such sentence (it ends with pkexec's status). `sudo tgos status` needs a terminal too, unless sudo asks for no password.

### PG-40 Firmware updates for SATA SSDs are not offered in Protected Gaming Mode, and no document says so

low, rare, read in the code, 0.1.10 has it

- **When:** A SATA SSD for which the firmware service LVFS has an update. The player looks in Discover or runs fwupdmgr.
- **What happens:** In Protected Gaming Mode fwupd cannot ask a SATA disk who it is, so the disk is missing in `fwupdmgr get-devices` and Discover offers no update for it. In General mode it can; NVMe SSDs and BIOS updates are not affected.
- **Smallest repair:** Add firmware updates of SATA disks to KI-34 and to the SMART row of the table in docs/protected-gaming-mode.md: use General mode for them.
- **Test:** Real SATA SSD: `fwupdmgr get-devices` in both modes. Or a VM with QEMU's ahci disk: the plugin's line 'failed to IDENTIFY' in Protected Gaming Mode only.
- **Seen in:** fwupd 2.1.10, the base's version: plugins/ata/fu-ata-device.c:551 sends cdb[0] = SG_ATA_12 (0xa1) by SG_IO, :921 opens the disk with FU_IO_CHANNEL_OPEN_FLAG_READ only, and :661 ends the setup with 'failed to IDENTIFY' on an error, so the disk is not listed. Linux v7.0 drivers/scsi/scsi_ioctl.c:267-357, scsi_cmd_allowed(): without CAP_SYS_RAWIO the opcode 0xa1 (GPCMD_BLANK) passes only for a disk opened for writing. The base's libfwupdengine.so has FuAtaPlugin, and fwupd.service starts long after the capability is gone. docs/protected-gaming-mode.md section 2 says that raw ATA/SCSI commands are lost and names SMART and hdparm; KI-34, the table and the help pages do not name firmware updates. The capability lock is in v0.1.10 too. Not run; NVMe SSDs and BIOS updates do not go this way.

### PG-41 The dashboard does not say that General mode is chosen for the next start, and cannot cancel it

low, rare, shown by a run, 0.1.10 has it

- **When:** The player chose General mode and put the restart off.
- **What happens:** Somebody chose General mode with `sudo tgos mode general` without --reboot and restarts later. The dashboard shows nothing about it, and its button for Protected Gaming Mode is off with 'Already running'.
- **Smallest repair:** Let the mode command write a small readable note in /run when General is chosen, and let the first page say that the next start is General mode with a button that cancels it.
- **Test:** UNIT: the dashboard's model with such a note: a line on the first page, and the Protected button enabled as cancel.
- **Seen in:** Ran the dashboard's model with a protected status: 'button: False Already running in Protected Gaming Mode (measured).' and 'model names the next start: False'; nothing in src/tgos/dashboard reads next_boot or next_entry. Code: src/tgos/dashboard/model.py:1417 (v0.1.10 has the same). Narrower than claimed: the dashboard and `ujust tgos-mode general` always restart at once, and a refused restart takes the choice back (undo_general) or says that it stays, with the command to cancel. So only the command without --reboot leads here, `sudo tgos mode status` shows the choice, and the next restart ends General mode.

### PG-42 With /boot full to the last block, a waiting General start cannot be canceled, and the dashboard advises a restart

low, rare, shown by a run, 0.1.10 has it

- **When:** General mode was chosen, and /boot is full or can only be read. The player wants to cancel.
- **What happens:** write_grubenv() makes a new file first and fails with 'No space left on device', so General mode stays chosen for the next start, and the restart that the dashboard advises carries it out. It is one General start; the one after it is protected again.
- **Smallest repair:** In write_grubenv(), on ENOSPC write the block in place when the existing file has the same size, as GRUB and grub2-editenv do. Then the dashboard's advice is right again.
- **Test:** UNIT: a full small tmpfs, or mkstemp that raises ENOSPC, with next_entry=tgos-general-0; afterward next_entry must be gone and the size still 1024. A failed remount must keep the error.
- **Seen in:** Ran cli_main('protected', reboot) on a full tmpfs of 64 KB: 'error: [Errno 28] No space left on device', rc 1, and next_entry is still 'tgos-general-0' afterward. Writing the same 1024 bytes into the existing file worked in the same state ('in place: {'boot_success': '1'}'). The dashboard's text for this answer was run too: 'Changing the mode didn't finish. Restart the PC normally. This window then shows which mode it's in.' plus the technical line with the cause. The quoted 'Restart the PC and try again' is the text for the other direction. Overdrawn: a read-only /boot is remounted (bootentries.ensure_writable), and on a damaged one writing in place would fail as well; the armed start is General for one start only, the menu stands for MENU_SECONDS with the normal line at the top, and the dashboard restarts at once, so a waiting choice exists only after `tgos mode general` without --reboot or a refused restart. v0.1.10 has the same write_grubenv().

### PG-43 When another system starts next, the button for General mode first advises a restart, which leaves TGOS; the real reason stands only in the technical line below

low, rare, shown by a run, new since 0.1.10

- **When:** Another system is first in the boot order, for example a change back to Bazzite that has not been started yet. The player presses the button for General mode.
- **What happens:** Another system is first in the boot order and the person presses the button for General mode. The command rightly refuses, but the window begins with 'Restart the PC and try again', and that restart starts the other system.
- **Smallest repair:** In interpret_mode() return why="other" also for the error that says 'General mode is offered only while a TGOS deployment is the default'; the text for "other" already fits.
- **Test:** UNIT: `tgos mode general` with leave_tgos() through interpret_mode and did_not_work: the text names `sudo bootc rollback` and does not begin with a restart.
- **Seen in:** Ran `tgos mode general --reboot` with the fixture leave_tgos of tests/test_bootentries.py (the default entry is Bazzite) through actions.interpret_mode and simple.did_not_work: why is '', and the text is 'Changing the mode didn't finish. Restart the PC and try again. If this comes back, report it to TGOS.', followed by 'In technical words: ... General mode is offered only while a TGOS deployment is the default: make one the default first (e.g. `sudo bootc rollback` back to TGOS)'. The same state with `protected` gives why 'other' and the right advice. So the reason is there, below the wrong advice, and not missing. 0.1.10 shows the command's message without that advice.

### PG-44 A misread SanDisk card that comes while the PC is locked is not repaired, also not after the unlocking

low, rare, shown by a run, new since 0.1.10

- **When:** A card of the type SD032 (KI-346) comes back at a wake-up or is put in while the PC is locked.
- **What happens:** A card that the kernel misreads as 'SD032' is put in, or comes back misread after a sleep, while the PC is locked. The base's repair runs two seconds later, finds no size because the card has no driver yet, and ends; at the unlocking the card gets its driver and udev is not told, so it stays a disk of 30.6 MB until it is taken out and put in again.
- **Smallest repair:** In Bus.open(), write 'add' to the uevent of each mmc device that waited, also when it has its driver now.
- **Test:** UNIT: the two runs above as a test of Bus('mmc').open(), expecting 'add'. Real hardware: such a card, put in at the lock screen.
- **Seen in:** Run: the base's sdcard-rescan.sh on a made-up /sys without block/mmcblk0: 'Found SD card with unexpected attributes at mmc0:d555 ... size: ', exit 0, no reset. Run: Bus('mmc').look() then open() of tgos-devices-while-locked on the same tree: driver '' while locked, after open() driver mmcblk, writes only drivers_autoprobe and drivers_probe, no 'uevent' (lines 221-230: 'add' is written only when the card still has no driver). Run again with the size there, the script says 'incorrectly detected, forcing a reset'. The rule wants ACTION=="add" (99-sdcard-rescan.rules), and the kernel's 'bind' does not match. A known card that comes back with the same data gets its driver at the next look and is repaired. KI-346 calls the misread card fixed and does not name this state. In v0.1.10 the repair never ran at all (KI-346) and nothing was held back. No real card was tried.

### PG-45 A keyboard whose driver fails at its first try at the lock screen works only after it is plugged in again, and the help page does not say so

low, rare, shown by a run, new since 0.1.10

- **When:** A loose plug or a slow start of the keyboard (error -71) at the lock screen.
- **What happens:** If usbhid refuses a new keyboard once at the locked screen, the program notes it as held and does not ask again until the unlocking. Pulling the plug and putting it in again repairs it at once, as on any Linux; the help page names only waiting and a restart.
- **Smallest repair:** Put 'pull it out and plug it in again' first in that row of the help page. Trying held parts of the kinds 03 and 09 again at the next few looks would be a small extra.
- **Test:** UNIT: the Kernel stand-in in which usbhid refuses once; after pull and plug it has its driver, and with a retry also without that.
- **Seen in:** Ran the program's Door with the Kernel stand-in of tests/test_devices_while_locked.py, usbhid refusing once: 'AFTER FIRST LOOK {1-1:1.0: ""} held [1-1:1.0]'; 'AFTER 40 LOOKS' the same, with no write about the device; 'PULLED AND PUT IN AGAIN {1-1:1.0: usbhid} held []'; after an unlocking 'usbhid'. The same stand-in with the screen open also leaves it without a driver: the kernel itself does not try a failed device again, so this is no loss against Bazzite. The help page's 'wait half a minute' (docs/when-something-goes-wrong.md:234) is meant for a guard that failed and starts again (D-371) and does not help here.

### PG-46 A USB 3 device that comes back at the locked PC over the slower USB 2 wires of the same socket waits until the unlocking

low, rare, shown by a run, new since 0.1.10

- **When:** A USB 3 device of a dock comes back over the USB 2 wires after a sleep, while the PC is locked.
- **What happens:** The slower connection has another port name and other descriptors, so by D-273's rule the device counts as new and is held. It works a moment after the unlocking; only a PC that somebody reaches from outside while it is locked loses its cable network until then.
- **Smallest repair:** In description() use one name for the two halves of a socket (the link port/peer in /sys), and compare maker, model and serial number instead of the descriptors when only the speed differs. Or name the case under Limits of D-273.
- **Test:** UNIT: the port 2-1, then its peer 1-1 with the same serial number. Real dock whose fast wires are covered, through a sleep.
- **Seen in:** Ran tests/test_devices_while_locked.py's stand-in kernel in a copy: a network adapter at 2-1, locked, back at 1-1 with the same maker, model and serial number and other descriptors: '1-1:1.0 (kind 02, 0bda:8153) waits until the PC is unlocked', while the sound card back at its own port: 'here before, and works: 1-3:1.0 ...'. After the unlocking both parts have their drivers. description() (tgos-devices-while-locked:118-125) uses the port's name and the descriptors, which differ at another speed. D-273 point 3 decides 'at the same port and with the same description and serial number', and the VM case a-dock-comes-back-at-a-locked-pc expects an adapter at another port to wait; the same socket at a slower speed is not named. No real dock was tried. Not in v0.1.10.

### PG-47 A keyboard that gives another serial number at each connection is named in the message after each unlocking in which it came back

low, rare, shown by a run, new since 0.1.10

- **When:** A keyboard that gives another serial number at each connection leaves and comes back while the PC is locked (KVM switch, hub, wake-up).
- **What happens:** Such a keyboard leaves and comes back while the PC is locked. Its description contains the serial number, so it counts as new each time and is named again; a keyboard with a steady serial number, or none, is not.
- **Smallest repair:** Remember for this start of the PC the port and the descriptors without the serial number of what was named once, and do not name the same again at the same port. This makes a copy of the keyboard at that port silent, so it needs a line in D-303.
- **Test:** UNIT: three serial numbers over three lockings, named once; another device at another port is still named.
- **Seen in:** Ran the stand-in kernel of tests/test_devices_while_locked.py with three serial numbers over three lockings: 'locking 3 serial A3 named: [My keyboard]' (the other two alike), and with the same number again: 'same serial named: []' twice. Code: image/files/usr/libexec/tgos/tgos-devices-while-locked:118-125 and 351-359. The serial number is part of what 'the same device' means on purpose (evidence/fixes/usb-while-locked/README.md:40), and the message itself says that there is nothing to do if it is the person's own keyboard. No keyboard that behaves so is named in the claim or in the records. Not in v0.1.10.

### PG-48 On a PC with two seats only the first seat's screen decides whether new devices work

low, rare, shown by a run, new since 0.1.10

- **When:** A second seat made with `loginctl attach`. The first seat is locked or at the login screen.
- **What happens:** While seat0 is locked or at the login screen, a device that the person at the second seat plugs in waits, without a message to that person. In the reverse case new devices work at once although the second seat is locked.
- **Smallest repair:** Name the limit in the help page's row and in D-273: with a second seat, the first screen decides, and the mask line switches it off. A loop over all seats is only worth it if somebody uses this.
- **Test:** UNIT: a stand-in loginctl with two seats, as above, for whichever rule is chosen.
- **Seen in:** Ran tgos-screen-open with a stand-in loginctl that knows two seats: 'seat0 locked=yes, seat1 locked=no -> exit 1' (closed) and 'seat0 locked=no, seat1 locked=yes -> exit 0' (open). The script asks only `loginctl show-seat seat0`, and tgos-devices-while-locked.is_open() asks nothing else. The records say 'the PC's own screen' (D-273, evidence/fixes/usb-while-locked/README.md) and never name a second seat; grep for seat0, seat1, multi-seat in docs gives nothing. The help page's row names unlocking and, for a PC at whose screen nobody logs in, `sudo systemctl mask --now tgos-devices-while-locked.service`, which also helps here. v0.1.10 has neither program.

### PG-49 A text console locked with `vlock` counts as an open PC

low, rare, shown by a run, new since 0.1.10

- **When:** A person locks a text console with vlock and leaves.
- **What happens:** A person logs in at a text console, locks it with vlock and leaves. TGOS sees an active session without a lock, so new devices get their drivers and an SD card is mounted, as at an open desktop.
- **Smallest repair:** In tgos-screen-open also count a running `vlock` of the session's user as a lock, or say in the record of the locked PC that only Plasma's lock and the login screen count.
- **Test:** UNIT: tgos-screen-open with a stand-in pgrep that finds vlock must exit with 1. VM: log in at tty3, start vlock, plug in a USB disk, look for its driver.
- **Seen in:** Ran the real tgos-screen-open with a stand-in loginctl (Class=user, State=active, LockedHint=no) and a pgrep that finds no kscreenlocker_g: exit 0, which means open. The base's /usr/bin/vlock has no text about logind or D-Bus in it (strings), only the console's own ioctl, so nothing sets LockedHint. No document names vlock or a locked text console.

### PG-50 D-273 does not name the base's small repair programs (HID-BPF), which still run for 27 model files' devices at the locked PC

low, rare, read in the code, new since 0.1.10

- **When:** A device from the list of udev-hid-bpf (27 programs in the base) is plugged in at the locked PC.
- **What happens:** A device from the list of udev-hid-bpf is plugged in while the PC is locked. It gets hid-generic as D-273 says, and udev also loads the small checked program that corrects this model's description. No driver of the model gets the device; only the record is incomplete.
- **Smallest repair:** One sentence in the limits of D-273 and in the record's 'What this does not do'. Do not skip the rule.
- **Test:** VM: QEMU's keyboard numbers in a copy of the list with one of the files, plugged in while locked, then `bpftool prog list`, to confirm the sentence.
- **Seen in:** Read, not run: base usr/lib/udev/rules.d/81-hid-bpf.rules:6 runs `udev-hid-bpf add` for ACTION add on the hid subsystem and asks for no switch; 81-hid-bpf-stable.hwdb has 33 entries for 27 files in usr/lib/firmware/hid/bpf. With the switch on, the kernel puts each device into the group generic (Linux v7.3 hid-core.c:2788), which the entries with g0001 and g* match and the three with g0004 do not. grep for hid-bpf in docs, image and evidence/fixes finds only tgos-read-settings.sh. The words of D-273 ('the plain driver, not the one for their model') stay true, because these programs are no drivers; 'no program' in point 1 is about devices that wait. The kernel checks each such program before it runs, the files are the base's own, and skipping them would take a repair away from a keyboard such as the Mistel MD770. v0.1.10 does not have the program.

### PG-52 The file that opens the network tools also opens whatever a later version adds to that group

low, rare, shown by a run, new since 0.1.10

- **When:** The player made programs-may-use-network-tools for one container. A later version puts more parts into this group, as E-661 did.
- **What happens:** A PC with /etc/tgos/programs-may-use-network-tools gets a later version that closes more under the same name. The new part stays open there, and only the journal of tgos-kernel-guards.service says so; no released version has this file yet.
- **Smallest repair:** Write into D-341 that parts added after 0.9 get a name of their own, so an old file does not open them.
- **Test:** UNIT: tests/test_kernel_guards.py keeps the set of guards of each group on a written list, so that adding one to network-tools fails until somebody decides.
- **Seen in:** Ran main() of tgos-kernel-guards with put_in() replaced, the file programs-may-use-network-tools and one more guard in that group: 'new-part: left open, as /etc/tgos says', exit 0. D-341 says on purpose that everything it closes is 'under its part network-tools' and that the file 'opens all of the above'. The group's growth in E-661 came before any release: v0.1.10 has no tgos-kernel-guards, so nobody has made the file under a smaller group. Whoever makes it opens 'network tools' by its name, and only for programs without root.

### PG-53 tgos-kernel-guards says 'closed' when the kernel has taken a guard, and does not try on the PC whether a program is refused

low, rare, shown by a run, new since 0.1.10

- **When:** The kernel takes a guard, but the guard has no effect.
- **What happens:** If the kernel took the six guards and they had no effect, the service would still end well and log 'closed for programs without root'. No state of a PC is known in which that happens; the one that was known, a kernel started without bpf in lsm=, is caught and reported.
- **Smallest repair:** After loading, let a child without rights try one harmless call per guard (for example an AF_ALG socket and a performance counter), and let the service fail with the name of the part that still answers.
- **Test:** UNIT: a stand-in kernel in which the trial call succeeds must make the service fail. VM: lab/small-kernel-vm.py with a guard that always says yes.
- **Seen in:** Ran main() with a stand-in kernel that takes everything and refuses no program: 'rc 0 | tgos-kernel-guards: perf: closed for programs without root: perf | calls {close, 28, 5, 6}'; it makes no trial call. The check for bpf in /sys/kernel/security/lsm is in main() with the comment 'the kernel takes the guards all the same, and never asks them' (D-264 point 4), and image/build/build.sh:294-297 stops at a kernel that cannot have the guards. All PCs with a version run the same kernel, and lab/small-kernel-vm.py and the VM cases kernel-parts-that-no-game-needs and androids-driver-and-programs try what programs get from it, in both modes. The guards are not measured and no verdict rests on them. Not in v0.1.10.

### PG-54 If a later kernel makes tcp_diag or unix_diag a module, the guard refuses it to ordinary programs; `ss` then falls back to /proc/net and still lists the connections

low, rare, shown by a run, new since 0.1.10

- **When:** tcp_diag or unix_diag is a module in a later kernel. Today both are built in.
- **What happens:** A program without root would not get the kernel's fast lists of sockets until root has loaded the module once. The base's `ss` shows TCP, UDP and Unix sockets all the same, with fewer details; only a program without such a second way would show nothing.
- **Smallest repair:** In the build's loop over /usr/lib/modules/*/config, also ask for CONFIG_INET_DIAG, CONFIG_INET_TCP_DIAG, CONFIG_INET_UDP_DIAG and CONFIG_UNIX_DIAG=y, so that a change is noticed. Nothing else is needed today.
- **Test:** UNIT: the build step with a config that has CONFIG_INET_TCP_DIAG=m must stop. VM, only if that ever happens: `ss -t` without root.
- **Seen in:** Ran the guard in the model of tests/test_kernel_guards.py: net-pf-16-proto-4-type-2-6, -type-1 and -type-2 give -1 (EPERM) for a program and 0 for root. Refuted: `ss` does not go empty. The base's own ss was run with its question changed to a family that the kernel here does not have (a direct question for that family is answered with -2, ENOENT, as for a missing module): `ss -tln`, `ss -uln` and `ss -xl` still listed the sockets, read from /proc/net. Today all of them are built in (base config CONFIG_INET_TCP_DIAG=y, CONFIG_UNIX_DIAG=y; modules.builtin has tcp_diag.ko and unix_diag.ko). The project knows the point: tests/test_kernel_guards.py, test_what_may_come_for_a_program, says that these lists are built in and that the names were compared by hand with the base of 2026-12-21. image/build/build.sh:294-298 checks only three settings of the kernel, not this. No plan of Fedora or Bazzite to change it was found. v0.1.10 has no such guard.

## Checked, and nothing to do

- PG-36 A controller of another maker than Valve that declares keys in the same HID device loses its hidraw node (decided in D-077) (covered): D-077 in docs/decisions.md ('no other exception by maker'; rejected alternative 5: a vendor collection beside the keyboard for every maker gives back every keyboard with its lighting in the same HID device), D-075, and docs/linux-annoyances.md:380-428, which says that every hidraw node that declares keys is taken, how to see it (`tgos-hid-keyboard` prints `keyboard`) and gives 'The way back for on
- PG-51 A USB headset or a braille display that is no HID device waits at the locked screen like every other device; the braille display is not named in the limits (covered): docs/decisions.md, D-273: decision 1 holds back every USB device that is no keyboard, mouse, other HID device or hub; its consequences say 'a headset, a stick, a printer or an Xbox controller that is plugged in at the lock screen works a moment later, after the unlocking'; rejected alternative 4 says why no notice comes ('The lock screen cannot show one'). docs/when-something-goes-wrong.md:234 say
