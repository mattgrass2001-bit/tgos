# Review of E-272 / KI-118 (commit 181fae6)

Verdict: **ready**, after two small record fixes (findings 1 and 3). No high findings.

Checked: 89 passed, 1 skipped. Diff scan for /home/, /root/, e-mail, MAC and certificate patterns: nothing found.

1. **Medium (doc overclaim), docs/decisions.md D-114 amendment, tools/installer-firmware-check.py INSTALL_IMG_ONLY comment, evidence README E-272.**
   "The network comes up in the installer's own system, not in the initrd" is stated as fact. Nothing in the repo proves it.
   - It is plausible for an Anaconda ISO boot. Dracut mounts install.img as the root, and NetworkManager and udev run there.
   - dracut has no Wi-Fi support, so the initrd cannot bring a Wi-Fi link up.
   - The unverified part is the failure mode. If dracut's initrd contains `mt7921e` or `mt7925e`, the probe in the initrd finds no firmware and fails. A later coldplug in the real root may not re-probe a module that is already loaded.
   - I found no check that the 0.1.8 initrd lacks these drivers. evidence/fixes/installer-firmware/mediatek.txt lists only install.img's drivers.
   - Fix: say "expected, THEORETICAL; Wi-Fi is not needed before switch-root". Add a lab step to list the initrd's `mt79*` modules. Mark the claim [UNTESTED] until a MediaTek card has connected in a VM or on a PC.
2. **Low (regex slightly loose), FAMILIES "mediatek Wi-Fi".**
   Upstream names (mt792x.h, torvalds master):
   - MT7921_FIRMWARE_WM = mediatek/WIFI_RAM_CODE_MT7961_1.bin
   - MT7922 = mediatek/WIFI_RAM_CODE_MT7922_1.bin
   - MT7925 = mediatek/mt7925/WIFI_RAM_CODE_MT7925_1_1.bin
   - All three match the regex. Fedora ships them as `.bin.xz`, and `[^/]*` covers that. Not too strict.
   - The loose side: `MT7961_1a` is MT7920's firmware (MT7920_FIRMWARE_WM) and also matches. The regex also accepts `mt7925/WIFI_RAM_CODE_MT7961…`. The "4 files" in the control output are probably MT7961_1, MT7961_1a, MT7922_1 and MT7925_1_1, so one file is MT7920's.
   - The check passes if only one of the three chips has a file. A package that dropped MT7925 but kept MT7922 would pass. The package check still requires the RPM.
   - Fix: require one file per chip (three families), or document that "any one" is intended.
   - The ROM patch files (`WIFI_MT7961_patch_mcu_1_2_hdr.bin`, `WIFI_MT7922_patch_mcu_1_1_hdr.bin`, `mt7925/WIFI_MT7925_PATCH_MCU_1_1_hdr.bin`) are loaded before the RAM code. The check never looks for them. A package without the patches would pass and the card would still fail.
   - Fix: also require `WIFI_MT79(61|22|25)_patch_mcu`, or at least add a note.
3. **Low (stale text, outside the diff but made wrong by it), lab/image-iso.sh lines 33-37 and 226.**
   - The header still says "plus amd-, intel- and nvidia-gpu-firmware".
   - The die message says "would lack the graphics firmware (KI-06)".
   - The last step is only a message, but the test at lab/image-iso.sh (E-270) may pin that text. Update both to mention the fourth package.
4. **Low (scope creep in the records), evidence/fixes/installer-firmware/README.md "Lab case".**
   - It adds "(PR 151)" and a `--out DIR` instruction. This is unrelated to KI-118.
   - `--out` and `guard_outputs` do exist in lab/image-iso.sh.
   - The "PR 151" reference is not verifiable from the repo. grep finds nothing for it in the docs. Drop the number or link it.
5. **Low (test gap), tests.**
   - `test_judge_counts_every_missing_thing` and the 57-of-57 mutants cover judge(), INSTALL_IMG_ONLY and the counts. The six-case regex test covers the names.
   - Missing: a test that a file such as `mediatek/mt7925/WIFI_RAM_CODE_MT7961_1.bin` is rejected or accepted on purpose (finding 2).
   - Missing: a `.bin` without `.xz`.
   - Missing: a test that "RESULT: PASS" fails when only the initrd lacks Wi-Fi. `test_an_initrd_without_wifi_firmware_passes` does this, so it is fine.
   - Graphics counts still hold: PASS = 2*5 - 1 + 4 = 13, and the old total of 13 FAIL becomes 15 with +1 family +1 package. Both agree with control-output.txt (919 packages, 15 missing).
6. **Info (numbers).**
   - Mutants: 49 + 8 new = 57, which matches.
   - Tests: 79 → 89, and the run passes.
   - The "about 33 MB more" figure is the RPM size, not measured in an ISO. The records say "expected", which is acceptable.
   - Levels (UNIT, [UNTESTED]) are stated correctly in E-272, KI-118, status.md and D-114. I found no contradiction.
   - KI-118's "no card has been tried" is honest.
   - status.md's next-step column still says "a real PC without 'GPU failed to initialize'" with no Wi-Fi step. Add "a MediaTek card connecting".

Not verified: the ISO build itself (no podman here), and whether bootc-image-builder accepts the extra `-` line. It is plain YAML in the same list, and the E-270 equivalence tests cover the mechanics.
