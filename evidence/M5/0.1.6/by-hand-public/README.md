# TGOS 0.1.6 by hand again, after the packages were made public (2026-12-10, VIRTUAL, DEVELOPMENT.md E-056)

The same VM as the first session ([record](../by-hand/README.md)): `tgos-try`, installed by hand from the delivered installer ISO of 0.1.6 the night before. 6 GB memory, 4 CPUs,
OVMF with Secure Boot on and only Microsoft's keys, virtual TPM, emulated VT-d, no GPU. Mouse and keyboard only, sent to the virtual screen with `lab/vm-display.py`.
Automated input ([what that means](../../../../docs/overview.md#method)), no human tester. Local time 08:51 to 09:10 (CST). A virtual PC proves nothing about a real one.

**When:** the four packages had been public for about half an hour, `stable` was 0.1.6 (run 48566458043), and the first real update from GitHub's registry had just passed in another
VM ([log](../github-update.txt)). In the first session `hold` had ended with the registry's "unauthorized", because the packages were still private; this session shows what that
session could not. The account, its password and the passphrase exist only in this VM.

| Picture | Step | Result |
|---|---|---|
| | Start, passphrase, login | As in the first session |
| [01](01-daily-update-timer-on-and-the-source.png) | In a terminal: `systemctl is-enabled uupd.timer`, `systemctl list-timers uupd.timer`, `rpm-ostree status` | **The daily update is on** in a system installed from the delivered ISO ("enabled"); its next run: the next morning, 04:07. The system follows `ostree-image-signed:docker://ghcr.io/mattgrass2001-bit/tgos:stable`, digest `sha256:6f0df29a...` |
| [01a](01a-two-starts-and-no-run-of-the-daily-update.png) | `journalctl --list-boots`, `journalctl -u uupd.service` | **The daily update had not run yet:** the system has started twice (00:37 to 00:53 in the first session, and from 08:51), and the journal of `uupd.service` has no entries in either start. No 04:00 passed while the VM was on. Picture 01 shows "LAST 06:39:04" for the timer although the VM did not run then: most likely the time at which the timer was first set up in the first start, taken from a clock that was six hours ahead early in that start. That explanation was not checked |
| [02](02-hold-asks-for-the-password.png) | `ujust tgos-updates hold` | "Updates come from ghcr.io/mattgrass2001-bit/tgos:0.1.6 and must be signed with TGOS's key." The desktop's password window names the command, `bootc switch --enforce-container-sigpolicy ... ghcr.io/mattgrass2001-bit/tgos:0.1.6` |
| [03](03-hold-follows-0.1.6.png) | The password | **`hold` works by hand:** "Queued for next boot: ostree-image-signed:docker://ghcr.io/mattgrass2001-bit/tgos:0.1.6", the same digest, "This PC stays on version 0.1.6 until you run: ujust tgos-updates" |
| [04](04-plain-helper-asks-for-the-password.png), [05](05-plain-helper-follows-stable-again.png) | `ujust tgos-updates`, the password | The hold is ended: "Queued for next boot: ostree-image-signed:docker://ghcr.io/mattgrass2001-bit/tgos:stable" |
| [06](06-updater-app.png) | Bazzite Portal, "Manage Bazzite", "Update your system", "Update Now": the Bazzite Updater | One card, "Last Update: 25 November 2026" (the date of the Bazzite base, kept on purpose: DEVELOPMENT.md section 5a) |
| [07](07-updater-app-start-update.png), [08](08-updater-app-done-exit-0.png) | "Start update" | **No password asked.** System, Brew and Flatpak each get a check mark, "System Updated!"; the console ends with "Command finished with exit code 0 and exit status 0" |
| [09](09-updater-app-asks-for-a-restart.png) | Closing the updater | "You must reboot to apply system updates": the entry that the plain helper had queued in step 05 (same digest, address `stable`) |
| [10](10-updater-system-part-asked-github.png) | The updater's journal in a terminal, and `rpm-ostree status` | Its system part asked `ghcr.io/mattgrass2001-bit/tgos:stable`: "No changes in: ...", then ran its own update ("System module has completed."). A second run came from a key press that reached the updater window by mistake; it found nothing either |
| [11](11-portal-verified-image-no-action.png) | Bazzite Portal, "Move to a 'verified' image" (on Bazzite: a rebase from an unsigned to a signed Bazzite image) | "System is either already verified or a custom user image. No action needed." Nothing is changed |
| [12](12-portal-testing-track-gives-the-tgos-way.png) | Bazzite Portal, "Move to the testing update track" (on Bazzite: a rebase to Bazzite's testing image) | TGOS's explanation with the commands, as for the stable track in the first session. Nothing is rebased |
| | The VM was switched off from outside afterward | |

**What this session adds:** `hold` and its end work by hand in the desktop, each with the desktop's password window; the updater app's "Start update" works with the public packages
and asks GitHub's address; the daily update is on in a system from the delivered ISO; two more actions of the Bazzite Portal do not take a PC away from TGOS.

**Not shown:** a new version found by the daily update itself (there is none newer than 0.1.6 yet: planned with 0.1.7); the NVIDIA image loaded from GitHub; anything on a physical PC.
Seen again (a known issue of 0.1.6, fixed on the developer branch): the terminal greeting still names Bazzite's image (as in picture 14 of the first session).
