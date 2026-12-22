# Two sound defaults (E-290, D-145, D-146, KI-170)

**Level: UNIT**, and runs of the base's own programs on devices that do not exist, in a cloud container. No PC, no sound and no controller was used. Base of the image: Bazzite 45.20261207 (`lab/bases.sh`).
What the two changes do and why is in [linux-annoyances.md](../../../docs/linux-annoyances.md#sound), items 17 and 18, and in the decision records.

## What is here

- `run.sh`, with its output in `run-output.txt`: the tests of `tests/test_everyday_sound.py` on this tree, on an image and a build without the new files, and against planted faults. About 30 seconds.
  That every test fails without the new files says little: most of them fail there because a file is missing. The planted faults are what shows that the tests can see a wrong file.
- `on-the-base.sh`, with its output in `on-the-base-output.txt`: takes the folder that `tools/unpack-base.py` made, puts an overlay on it, installs TGOS's files as the build does, runs `image/build/sound-profiles.py`, and starts the
  base's programs in their own namespaces. About 50 seconds. `base/` holds the scripts that run inside. It prints what it sees and judges nothing; the table below is the reading of it.
- `review.md`: the independent review of the first version, and what was done about each finding.

## What the runs on the base show

| Case | Result |
|---|---|
| TuneD and tuned-ppd start on a new PC | `balanced-bazzite`; the analog chip `on`; Intel's and AMD's HDMI chips `auto` |
| "Performance", "Power Saver", "Balanced" chosen over D-Bus, as the desktop does | `on`, `auto`, `on`; HDMI chips always `auto` |
| TuneD ends | `auto`, and the script's note is gone |
| A laptop: unplugged with the battery's profile; "Performance" chosen on battery; plugged in without a change of the setting (KI-170, d); "Balanced" chosen | `auto`, `auto`, `auto`, `on`. The battery's profile was chosen by its name: UPower, which tells tuned-ppd about the battery, did not run |
| Unplugged while the profile stays the same (as with "Performance") | the chip stays `on` (KI-170, d) |
| The owner's empty profile `tgos-sound-awake` in `/etc/tuned/profiles` | the chip stays `auto` |
| The PC changes to an image without TGOS's profile, with its `/etc` | TuneD applies the saved profile, over two starts. The change of the image was made by hand in the overlay, not by `bootc switch` |
| The order in TuneD's log | the kernel's parameter is written first, the script runs after it. The kernel gives the chips back to its power saving when that parameter changes to another value above 0 (`param_set_xint`; not on boards of its denylist), so the order matters |
| SELinux | the base's policy allows `tuned_t` to write `sysfs_t` files, to keep the note in `/run/tuned` and to start the script. Read from the policy: nothing is labelled in the container |
| WirePlumber without the rule: mainboard, monitor, DualSense | the DualSense becomes the default speaker and microphone |
| The same with the rule | the mainboard stays the default for both |
| Both again with the split devices that the base's ALSA profile makes of a DualSense | the same results; a choice by hand wins |
| Only a monitor and the DualSense | without the rule the controller, with it the monitor; the microphone is the controller's, because there is no other |
| A USB headset and the DualSense | the headset |
| Only the DualSense | the DualSense |
| The DualSense's speaker, then its microphone, chosen with `wpctl set-default` | the choice wins |
| Names of the DualSense Edge, the DualShock 4 and its USB adaptor | priority 100; Sony's INZONE headset and a HyperX headset keep theirs |

## How real the runs are

- TuneD, tuned-ppd, dbus-daemon, `systemd-ac-power`, PipeWire, WirePlumber and `wpctl` are the base's binaries and scripts. `/sys` is a small made-up tree with three sound chips (`base/fake-sys.sh`): writing `on` there changes a file, not a
  chip.
- WirePlumber's own `scripts/monitors/alsa.lua` computes the names and priorities and applies the rules. The made-up devices are handed to its `createNode` (`base/fake-devices-tail.lua`), and in the place of an ALSA device it makes a null sink
  with the same name and priority (`base/fake-devices-head.lua`). The split devices use the base's loopback module on top of such null sinks.
- The device names of the controllers are from public reports, not read from a controller.
- Only the desktop base was used. The reviewer compared the NVIDIA base's TuneD, `ppd.conf` and WirePlumber files: the same.
- `tar` in the container wrote links that lead out of the folder as plain files that hold their target, so the unpacked tree is not an exact copy of the base. Among the files of TuneD, WirePlumber, PipeWire, D-Bus, ALSA and SELinux there is one
  such file, ALSA's `60-a52-encoder.conf`, which has no part here.
- TuneD prints errors about `/sys/devices/system/cpu`, which the made-up tree does not have. None names TGOS's script. "'' is not a valid number" in the output is TuneD's client in the moment before TuneD answers.
