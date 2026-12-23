# The new Bazzite base in the build: who made it, and what it must not bring

Section **base** of the 0.1.8 brief, 2026-12-11. All of it is VIRTUAL: containers of the images, and one virtual machine for `/dev/uhid` and the udev rules. No
real PC was touched, the lab has no racing wheel, nothing ran on GitHub, and no image of 0.1.8 was started.

TGOS 0.1.8 is built on Bazzite 45.20261207 (kernel 7.3.6-ogc4.1), desktop and NVIDIA. The digests of both stand only in
[lab/bases.sh](../../../../lab/bases.sh); until 0.1.7 the desktop one stood in three files.

| What | Result | Raw log |
|---|---|---|
| Both bases have Universal Blue's signature. A foreign key, a changed key file, an unsigned image, another maker's image and a tag are refused, and then nothing is built | 16 of 16 | [signature.txt](signature.txt) |
| The same rule with podman 4.9, the version line of GitHub's machines | 5 of 5 | [signature-podman49.txt](signature-podman49.txt) |
| The check does not change what is built: same base in the storage, same image id | 7 of 7 | [same-image-id.txt](same-image-id.txt) |
| No udev rule gives input devices away | the old base passes, one rule stops both new ones, both trial images pass | [udev-check.txt](udev-check.txt) |
| This check finds what the real udev does, with 10,000 random sets of rules for 19 devices in a virtual machine | nothing missed; in an earlier version of it the same comparison finds 153 mistakes with 400 sets. **Corrected 2026-12-15:** this holds only for the rules that the comparison makes up; see [the correction](#correction-2026-12-15) | [udev-compared.txt](udev-compared.txt) |
| What that rule does, in a virtual machine | with it a user without any group types an A; with TGOS's file, and without any rule, `/dev/uhid` does not open | [uhid-vm.txt](uhid-vm.txt) |
| `ujust check-anticheat` looks and never changes the boot entry | 11 of 11 | [recipe.txt](recipe.txt) |
| Nothing else in the base takes a protected parameter away | Bazzite's recipe stops both new bases, both trial images pass. **Corrected 2026-12-15:** only what the check reads; see [the correction](#correction-2026-12-15) | [rollback-check.txt](rollback-check.txt) |
| `quiet rhgb` of the base on the boot line | never twice; K-6, the IOMMU list and the General entry are not disturbed | [kargs-flows.txt](kargs-flows.txt), [kargs-judged.txt](kargs-judged.txt), [installer-kargs.txt](installer-kargs.txt) |
| A later base with a worse word stops the build | 11 of 11 | [gen-kargs.txt](gen-kargs.txt) |
| Both images build, and differ from 0.1.7 only as expected | yes | [builds/](builds) |
| The new tests fail on the old code | 48 of 108 do. The others test the new script `udev-check.py` itself (13 of them fail on an earlier version of it), or say that harmless things pass | [tests-fail-on-old.txt](tests-fail-on-old.txt) |
| All unit tests | 1918 pass, 4 are skipped | [unit-tests.txt](unit-tests.txt) |

The scripts are in [tools/](tools). From the logs one line is taken out that podman prints about the lab's storage at every call.

### Correction, 2026-12-15

An independent tester found the two claims above too wide ([prover/PROVER.md](prover/PROVER.md), F1 and F2). The random rules of
[udev-compared.txt](udev-compared.txt) use few words. With other words, 30 udev and tmpfiles lines gave `/dev/uhid`, `/dev/uinput` or input event nodes to every
user, to a group, to uid 1000 or to the person at the screen in the real udev 255 or systemd-tmpfiles of a container, and `udev-check.py` passed them. Examples:
`[[:alpha:]]` in a name, `./uhid` in a static node, `{uhid,uinput}` in tmpfiles, `GROUP="wheel"`, a program that root runs. `rollback-check.py` missed six
forms, among them a script that a recipe calls, a systemd unit and a Python module. Both checks were changed, and the tester's lines are now tests:
[FIXES.md](FIXES.md). Three more forms came up while fixing them and are tests too. `udev-check.py` now names 21 read rules instead of the 15 of section 2: six
of systemd's and the wheel package's own rules now count and were read. That is UNIT level, in a container. Bazzite's other rules were not at hand, so the first
real build of a later version is where a false stop would show. This record's other results stand as they were.

## 1. No base without Universal Blue's signature

Until 0.1.7 the lab pulled the base with a rule that takes any image. On GitHub the machine's own podman did the same with the Bazzite image in which all scripts of
the workflow run, as root, and two of them with the signing key. The digest fixed what came; nothing showed that Universal Blue had made it. (The base of the build
itself was loaded there under the rules inside that image, which do ask for the signature.)

Now `checked_base` in `lab/bases.sh` brings a base in with skopeo and a rule of its own: refuse everything, except an image of `ghcr.io/ublue-os` with a signature
of the key [lab/ublue-os.pub](../../../../lab/ublue-os.pub) for its own repository. The key comes from Universal Blue's repository on GitHub. The bases of 0.1.7 and
0.1.8 hold the same file, and its hash stands in `lab/bases.sh`. A base that is in the storage already is checked again, which takes a second. skopeo asks the rule
before it copies anything, so a refused image never gets into the storage, and `lab/image-build.sh` stops.

Bazzite's own rule also accepts a second key of Universal Blue (`ublue-os-backup.pub`). The build takes only the one with which both bases are signed. If Universal
Blue changes over one day, the build stops, and a person decides.

On GitHub [base-rule.sh](../../../../.github/scripts/base-rule.sh) gives the machine's podman the same rule, in each of the four jobs. It first names a key that was
made on the spot and expects a refusal, because a podman that does not read the rule would let everything in without a word.

Not shown: a run on GitHub, and the download of a whole base (11 GB) through the check, because both bases were in the lab's storage. Whole downloads were done with
a small image of Universal Blue.

## 2. `/dev/uhid`

Whoever may open `/dev/uhid` can make keyboards, mice and controllers with any name, maker and number. The new base's package `logitech-trueforce`
([its files](wheel-package.txt)) has the rule `KERNEL=="uhid", MODE="0666"`. The base of 0.1.7 had neither the package nor such a rule.

The kernel loads its part of it when root opens the device for the first time, as the Bluetooth service does for some keyboards and controllers. At that moment the
rule counts, and from then on every program of every user could have used it: [uhid-vm.txt](uhid-vm.txt).

TGOS puts a file of the same name in its place, without that line. The file's other line stays. Why not give the device to the person at the screen only, as Steam's
rule does with `/dev/uinput`? Because `/dev/uhid` gives more: a device on any bus, with the kernel's own drivers for it and a `hidraw` node beside it. And the
package's rule `72-logitech-g923-rebind.rules` loads a module and changes drivers as root for HID devices with the numbers of a G923 wheel. With `/dev/uhid` closed
only real hardware has such numbers, so that rule can stay for those who own the wheel.

| | 0.1.7 | Bazzite 45.20261207 | 0.1.8 |
|---|---|---|---|
| `/dev/uinput` (plain input devices) | the person at the screen (Steam Input) | the same | the same |
| `/dev/uhid` (whole HID devices) | root | everybody | root |

So programs of the person at the screen can still make plain input devices, as in 0.1.7 and in every Bazzite.

**What the owner of a Logitech wheel loses:** the program `logi-ffb`, which is not in the image, works only as root. It makes a second, virtual wheel for the
DirectInput force feedback of a few games; its authors name iRacing, Le Mans Ultimate, RaceRoom and rFactor 2. The wheel's driver, steering, buttons, settings,
TrueForce and the force feedback of other games do not need `/dev/uhid`. This was read in the package and its source, not tried with a wheel.

**Sunshine** (streaming games to another device, `ujust setup-sunshine`) can also use `/dev/uhid`, for a virtual PlayStation controller. Its makers have a udev rule
of their own for it, for the person at the screen. Whoever installs that with the administrator's password opens the device, in 0.1.7 as in 0.1.8.

[image/build/udev-check.py](../../../../image/build/udev-check.py) stops the build if a udev rule or a line in `tmpfiles.d` gives an input device to everybody, if
a rule gives the device of every keyboard to the programs of the person at the screen, or if a rule runs a program as root for a device that a program can make up
with `/dev/uinput`. Fifteen rules of today's base were read and stand there with the reason why each is all right. Fourteen of them were in the base of 0.1.7 too.

The fifteenth is new and belongs to the same package: on a PC with such a wheel every user may change the wheel's settings (range, force, pedals, lights). TGOS
leaves it as it is, because it reaches nothing but a real wheel. The rule would also open a file for raw commands to the wheel, but the driver in the image was
built without that file ([wheel-driver.txt](wheel-driver.txt)).

## 3. `ujust check-anticheat --unset-kargs`

After one question Bazzite's recipe deletes `lockdown=integrity`, `intel_iommu=on`, `iommu.passthrough=0` and `sysctl.kernel.kexec_load_disabled=1` from the boot
entry. The next start is then no Protected Gaming Mode. TGOS's recipe of the same name runs Bazzite's check as before. The two options that change something only
name TGOS's own ways: General mode, and `ujust tgos-restore-parameters`.

`rollback-check.py` now also stops the build if any recipe, program or TuneD profile of the base may take a word of `data/protected-kargs.conf` away or set another
value for it. Three places are allowed: Bazzite's recipe, as long as TGOS's stands in front of it; TuneD itself, which takes back only what it has added; and its
profile for Amazon's servers, which nothing here turns on and whose `iommu.strict=0` is for ARM processors only. In the old base the check stops too, at a recipe
that only prints such a command: what cannot be judged counts as a hit.

In the container, `pkexec` and `rpm-ostree` were stand-ins that wrote down what they were asked to do.

## 4. `quiet rhgb`

The new base has `/usr/lib/bootc/kargs.d/10-bazzite-plymouth.toml` with these two words. **TGOS keeps the file.** Tried with the real bootc 1.17.1 and ostree 2026.4
in containers, in [eleven ways](kargs-flows.txt) of updating and of changing between Bazzite and TGOS. In the log A is 0.1.7, K is 0.1.8 with the file, R is 0.1.8
without it, L a later TGOS without it, and B the new Bazzite; `>` is `bootc switch`, the others are `bootc upgrade`.

- bootc never puts a word there twice. A PC that was installed from the ISO has both words already, and its line stays as it is.
- All 15 protected words stand on every line of TGOS. K-6 and the IOMMU list find nothing, and the General entry loses exactly the protected words
  ([kargs-judged.txt](kargs-judged.txt)).
- The installer adds only words that are missing ([installer-kargs.txt](installer-kargs.txt), with a stand-in for ostree).
- Without the file a PC that changes from this Bazzite to TGOS would lose the words. A later TGOS without it would take them from every PC, so it should not go
  without a reason.

One difference: a PC or VM that was made from the disk image (qcow2) had neither word. From the update on it starts with the picture instead of text.

`gen-kargs.py` now judges what files of the base in that folder say, because their words reach every PC with the next update. A word that breaks TGOS's own rules
stops the build ([gen-kargs.txt](gen-kargs.txt)).

## 5. The two trial images

`localhost/tgos:0.1.8-wip` (id `b7f73997fbe2`, tree of 08:17 UTC) and `localhost/tgos-nvidia:0.1.8-wip` (id `5ccb2a3907c0`, tree of 08:54 UTC). The other sections
were still at work, so the ids say nothing about the release. The recipe and the udev file of this section are final in both, only the text `image/README.md` has
changed since ([same-files.txt](builds/same-files.txt)). `udev-check.py` and `rollback-check.py` became stricter after the builds. Their last version ran on both
finished images, on both bases and on 0.1.7 ([udev-check.txt](udev-check.txt), [rollback-check.txt](rollback-check.txt)). With it all steps of the build ran once
more on both bases, with the tree of 11:34 UTC, in a container and without making an image of it ([build-steps.txt](builds/build-steps.txt)).
[compared-with-0.1.7.txt](builds/compared-with-0.1.7.txt): TGOS puts the same files on the base as in 0.1.7, and the udev file. In these records the base brings
only its kernel (7.3.6-ogc4.1), systemd 262.2 and `quiet rhgb`; what else is new in it was compared before ([E-060](../../../M4/0.1.8/base/README.md)). The 15
protected words are the same. Lint, the reference lists of shim and GRUB, and the comparison of the boot files with Bazzite's pass, and no file differs in only one
of the two variants.

More with the desktop trial image:

- [update-helper.txt](builds/update-helper.txt): `ujust tgos-updates` with the real bootc, ostree and rpm-ostree of the new base: 241 of 241 facts in 28 scenarios.
- [github-scripts.txt](builds/github-scripts.txt): the signing and publishing scripts with the new base as their tools: 39 of 39.
- [cmdline-words.txt](builds/cmdline-words.txt): its programs read the same 263 words of the boot line as the list of the section kernel.

And with both bases, [dashboard-needs.txt](builds/dashboard-needs.txt): the packages of the dashboard are there and its toolkit can be loaded (no window was opened).

## What went wrong on the way

| What happened | Cause | Now |
|---|---|---|
| The first try in the virtual machine failed for TGOS's file ([log](uhid-vm-without-restart.txt)) | `/dev/uhid` keeps its rights until the next start, also when the rule is gone | the test restarts before each rule |
| The first versions of `udev-check.py` passed over some 500 rules of the base, also when the trial images were built | if a file sends certain devices to a label and all others to its end, it took the rules behind the label for out of reach; this came out when the script was read once more | every way through a file is followed, and the real udev is asked the same questions ([udev-compare.sh](tools/udev-compare.sh)). Of those rules only the wheel's was new to the list |
| The update helper's test failed in its first scenarios | its test registry must answer within some 15 seconds, and on the busy hard disk the first start of Python took 11 | its files are read once before ([helper-run.sh](tools/helper-run.sh)) |
| The first build took 35 minutes, the second 7 | podman looks at the folders of all 256 layers, one after the other, and waited for its lock | [prefetch.sh](tools/prefetch.sh) reads them first, four at a time |
| No trial image was started | the export for a virtual machine ran at 1 MB/s and held podman's lock for everybody in the lab (09:09 to 09:14 UTC), so it was stopped | left to the release test |
| The GitHub scripts' test fetched `registry:2` from Docker Hub, which the brief does not allow as a source | the project's own script names that image, and it was not in the new lab yet | it is in the lab's storage now; still to be decided |
