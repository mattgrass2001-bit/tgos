> Kept as written on 2026-12-11 by the lead (brief) or the part's engineer (report). Paths in it are relative to the repository's root. The state of 0.1.8 is in [docs/status.md](../../../../docs/status.md), and what is still open is in [docs/known-issues.md](../../../../docs/known-issues.md).

# Report of the engineer for "base" (0.1.8 work, 2026-12-11)
The engineer's own report, as it returned it to the lead: converted to Markdown, paths made relative to the repository, nothing else changed. **Not checked by the independent prover** (its run stopped at a usage limit). See [docs/status.md](../../../../docs/status.md) and [docs/known-issues.md](../../../../docs/known-issues.md).

## Summary

TGOS 0.1.8 is now built on Bazzite 45.20261207, desktop and NVIDIA, and both digests stand only in lab/bases.sh. A base is taken only with Universal Blue's signature (key file and its hash in the repository), in the lab and in all four jobs on GitHub; a foreign key, a changed key file, an unsigned image, another maker's image or a tag stops everything before anything is built. The new base gave /dev/uhid to every user; TGOS replaces that one rule file, so the device belongs to root again as in 0.1.7. In a lab VM a user without any group typed an A with the base's rule and could not open the device with TGOS's file. The owner of a Logitech wheel loses only the use of the program logi-ffb without root, and that program is not in the image. The new build check udev-check.py stops both new bases as they come and passes 0.1.7's base and both trial images, with 15 rules that were read and allowed; compared with the real udev on 10,000 random sets of rules it missed nothing. `ujust check-anticheat` still runs Bazzite's check, but its two options that change the boot entry now only explain TGOS's own ways. rollback-check.py now also stops a base in which a recipe, a program or a TuneD profile may take a protected word away. Bazzite's new `quiet rhgb` file stays: in eleven ways of updating and switching with the real bootc no word came twice and all 15 protected words stayed, and gen-kargs.py judges the words of later bases. Both trial images build and differ from 0.1.7 only as expected; two of the checks became stricter afterwards, so they ran on the finished images, and all steps of the build ran once more on both bases with the final tree. With the desktop image the update helper's test passes 241 of 241 facts and the GitHub scripts' test 39 of 39. Of 108 new tests 48 fail on the old code (the others test the new script itself or say that harmless things pass); all 1918 unit tests pass, 4 are skipped. All of it is VIRTUAL: no trial image was started, nothing ran on GitHub, and there was no real wheel.

## Proven (by the engineer)

- VIRTUAL. Only Universal Blue's signature lets a base in, for both bases; five kinds of refusal stop before anything is built. Seen in the lab container with the real skopeo and the real ghcr.io (signature.txt, 16 of 16) and with podman 4.9 (signature-podman49.txt, 5 of 5).
- VIRTUAL. The check does not change the built image: same base in the storage and same image id with and without it (same-image-id.txt, 7 of 7).
- The digests of both bases stand only in lab/bases.sh: searched in the tree outside the evidence. What is left elsewhere is the old digest in documents and reference data, and the new one as a note of origin in data/wellknown-keys/index.json and two kernel tables of the section kernel.
- VIRTUAL. /dev/uhid: with the base's rule a user without any group typed an A in a VM (kernel 7.3.5, the rule files of the new base and of TGOS); with TGOS's file, and without any rule, the device does not open (uhid-vm.txt).
- VIRTUAL. udev-check.py stops both new bases at exactly 71-logi-ffb-uhid.rules line 6 and passes the old base, 0.1.7 and both trial images (udev-check.txt). Against the real udev 262 in a VM it missed nothing in 10,000 random sets of rules; the same comparison finds 153 mistakes in an earlier version, so it can fail (udev-compared.txt, run again at 11:21 UTC after the lab's repair).
- VIRTUAL. `ujust check-anticheat` runs Bazzite's check and changes nothing, with any of its options (recipe.txt, 11 of 11).
- VIRTUAL. rollback-check.py stops both bases as they come, at Bazzite's recipe, and passes both trial images (rollback-check.txt).
- VIRTUAL. `quiet rhgb`: with the bootc 1.17.1 and ostree 2026.4 of the image, in eleven ways of updating and switching, no word comes twice and all 15 protected words stand on every line of TGOS (kargs-flows.txt, kargs-judged.txt).
- VIRTUAL. A word in a later base's kargs.d that breaks TGOS's rules stops the build (gen-kargs.txt, 11 of 11).
- VIRTUAL. Both trial images were built: localhost/tgos:0.1.8-wip (b7f73997fbe2) and localhost/tgos-nvidia:0.1.8-wip (5ccb2a3907c0); lint, reference lists and the comparison of the boot files with Bazzite's pass, and they differ from 0.1.7 only as expected (builds/compared-with-0.1.7.txt).
- VIRTUAL. All steps of build.sh and `bootc container lint` pass on both bases with the final tree of 11:34 UTC, in containers that were thrown away (builds/build-steps.txt).
- VIRTUAL. With the desktop trial image: the update helper's test 241 of 241 facts in 28 scenarios (builds/update-helper.txt), the GitHub scripts' test 39 of 39 (builds/github-scripts.txt), the same 263 command-line words as the kernel section's list (builds/cmdline-words.txt).
- VIRTUAL. 48 of the 108 new tests fail on the old code (copied with git show), 13 fail with an earlier udev-check.py (tests-fail-on-old.txt); the whole suite: 1918 passed, 4 skipped at 11:33 UTC (unit-tests.txt).

## Not proven

- No run on GitHub. The new step in the four jobs was only tried in the lab with podman 4.9 from a Fedora 39 container. That GitHub's build gives the same digest as the lab's for 0.1.8 is therefore not shown either.
- No fresh download of a whole base (11 GB) went through the check, because both bases were in the lab's storage. Whole downloads were done with a small image of Universal Blue.
- No trial image was started. The export for a VM ran at 1 MB/s on the busy disk and held podman's lock for everybody, so I stopped it. This is left to the release test.
- No complete image build with the last versions of udev-check.py and rollback-check.py: both became stricter after the trial builds. They ran on the finished images, and all build steps ran with the final tree in containers, but without the final commit of an image.
- No real Logitech wheel. What its owner loses was read in the package and its source.
- The recipe check-anticheat was tried with stand-ins for pkexec and rpm-ostree, the installer's parameter step with a stand-in for ostree; not with a real boot loader.
- The trial images hold the other sections' files as they were at 08:17 UTC (desktop) and 08:54 UTC (NVIDIA); their ids say nothing about the release.

## Open

- Decisions I made, please confirm: /dev/uhid belongs to root only, not also to the person at the screen; `quiet rhgb` stays; Universal Blue's backup key is not accepted, so a change of their key stops the build until a person changes lab/ublue-os.pub and its hash.
- The new base lets every local user change the settings of a real Logitech TrueForce wheel (range, force, pedals, lights). I left that as it is, because it reaches nothing but such a wheel. A later driver that is built with its debug file would have that file opened by the same rule without the check noticing.
- TGOS_RELEASED in image/Containerfile is 2026-12-11: set it on the day of the release.
- Every build now needs the network for the signature check, also when the base is in the storage already.
- image/README.md describes the changes of the sections menu and installer as they stood at 11:33 UTC: read it once more when both are done.
- lab/github-scripts-test.sh and lab/image-update-test.sh use docker.io/library/registry:2. My run of the first one fetched it from Docker Hub, which the brief does not name as a source. Decide whether that is fine or whether another source is wanted.
- My try to export a trial image held podman's lock for everybody in the lab from 09:09 to 09:14 UTC. A `skopeo copy` from containers-storage does this; on the slow disk it should not run while others work.
- The first image build on the lab's hard disk took 35 minutes, the second 7: evidence/fixes/real-pc/base/tools/prefetch.sh reads the layers first and helps before a release run.
- Existing risk, not caused by this change: .github/scripts/common.sh chooses its work folder by free space at every step, so it could change between two steps of one job.
- Left in the lab for you to delete (I removed nothing): /srv/tgos-lab/work/base (1.6 GB); the stopped VM base-uhid (/srv/tgos-lab/vms/base-uhid, 1.8 GB); in the container /var/tmp/same-id.vBgU2o, /var/tmp/same-id.WCF153 and /var/tmp/cmdline-words.w08tJ4; the images localhost/base-podman49, registry.fedoraproject.org/fedora:39 and, if unwanted, docker.io/library/registry:2; localhost/tgos:0.1.8-wip and localhost/tgos-nvidia:0.1.8-wip when nobody needs them any more.
- In the work tree lie 29 Python cache files owned by root (src/tgos and lab, written between 06:51 and 09:17 UTC by runs in the container). Git ignores them and the build leaves them out; I did not find out whose they are.

## Needs from others (documents, lab scripts, release test)

- **file:** README.md; **change:** Line 176-178, the list of files after whose change a release starts again at step 1 ("or to `lab/image-build.sh`, `lab/lib.sh` or `lab/bases.sh`"): also name `lab/ublue-os.pub`. Line 85: the ISO's name at the release.
- **file:** lab/release-all.sh; **change:** Line 8, the same list in the comment of --start-at: also name lab/ublue-os.pub.
- **file:** lab/helper-harness.sh; **change:** Line 128, `for i in $(seq 1 50); do` (waiting for the test registry): 300 tries instead of 50. On the lab's hard disk the first start of Python alone took 11 seconds, and the first scenarios then failed. The loop ends at the first answer, so nothing gets slower.
- **file:** .github/scripts/build-in-container.sh; **change:** Line 2, the comment "The rules in that image require Universal Blue's signature for the base image that podman loads here." is no longer how it works. Proposal: "lab/image-build.sh brings the base in with the rule of lab/bases.sh: only with Universal Blue's signature (lab/ublue-os.pub)."
- **file:** docs/requirements-matrix.md; **change:** Line 208, TGOS-KEY-1 ("partly: base pinned by digest, its signature unverified"): since 0.1.8 the build takes the base only with Universal Blue's signature (skopeo with lab/ublue-os.pub, in the lab and on GitHub; evidence/fixes/real-pc/base/signature.txt), so the text "It does not verify the base image's signature: no TGOS script runs `cosign verify`" and the sentence about GitHub's build must change too. Keep "not yet run on GitHub" until the first run there. Line 257, "No implemented check yet": take out "TGOS-KEY-1 (the base image's signature)".
- **file:** DEVELOPMENT.md; **change:** New log row (text in log_text). Lines 324-328, "Then: 0.1.8 on the newer Bazzite base": done are /dev/uhid with its build check, check-anticheat with its build check, `quiet rhgb`, the one place for the desktop base and the signature check; `virtio_mmio.device` and the kernel tables belong to the section kernel. Line 57 (D-002) names the old base and kernel.
- **file:** packaging/dashboard/README.md; **change:** For the section status: line 44 names the old base (sha256:b0c3d992...). Both new bases have all the packages of the table and GTK 4.24 / Adw 1.10 can be loaded: evidence/fixes/real-pc/base/builds/dashboard-needs.txt.
- **file:** docs/architecture.md; **change:** Lines 59, 63 and 504 name the old base (45.20261125, sha256:b0c3d992...) and kernel 7.3.5-ogc3.1: now 45.20261207, digests in lab/bases.sh, kernel 7.3.6-ogc4.1. Section 2 could say that the base is taken only with Universal Blue's signature.
- **file:** docs/vendor-submission.md; **change:** Lines 30, 52, 57-58, 314, 329 and 358 name the old base, kernel and kernel tables: update them when 0.1.8 is released (314, 329: the new tables of the section kernel).
- **file:** docs/threat-model.md; **change:** Lines 139, 140, 181, 273, 454, 457 and 465 name kernel 7.3.5 or the old base. Section 4.6 could get two rows: the base is taken only with Universal Blue's signature; made-up input devices: /dev/uhid belongs to root, /dev/uinput stays with the person at the screen (Steam Input), udev-check.py watches later bases.
- **file:** docs/install-and-recovery.md; **change:** Line 259, `ujust check-anticheat`: add that it only looks, and that its options --unset-kargs and --set-kargs explain TGOS's own ways (General mode, `ujust tgos-restore-parameters`). Lines 117, 122 and 126: the ISO's name at the release.
- **file:** docs/final-report.md; **change:** Line 254 ("TGOS 0.1.7, like 0.1.6, is built on 45.20261125 with kernel 7.3.5") and line 55 (the ISO's name): at the release.
- **file:** docs/physical-validation.md; **change:** Line 194, "IO-1 on an AMD APU: with the kernel of 0.1.7 (7.3.5 ...)": also say it for 0.1.8's kernel 7.3.6 (E-060 found that Linux 7.4's change is not in it).
- **file:** data/reference/README.md; **change:** Lines 40 and 79, and in data/reference/shim-allowlist.json lines 913 and 961-962: they name the old base as the source of shim 16.1-7. The file is the same in the new base, so at most a note of origin is needed, no new value.
- **file:** evidence/README.md; **change:** Add a line for the new folder `fixes/real-pc/base`: the signature of the base, /dev/uhid and the udev check, check-anticheat, `quiet rhgb` and the two trial images of 0.1.8 (2026-12-11, VIRTUAL).

## Files changed

- lab/bases.sh
- lab/ublue-os.pub
- lab/image-build.sh
- .github/scripts/base-rule.sh
- .github/workflows/image.yml
- image/Containerfile
- image/README.md
- image/build/build.sh
- image/build/gen-kargs.py
- image/build/rollback-check.py
- image/build/udev-check.py
- image/files/usr/lib/udev/rules.d/71-logi-ffb-uhid.rules
- image/files/usr/share/ublue-os/just/60-custom.just
- src/tgos/__init__.py
- tests/test_base_checks.py
- tests/test_update_source.py
- evidence/fixes/real-pc/base/ (new folder: README.md, raw logs, builds/, tools/)

## Proposed DEVELOPMENT.md row

**0.1.8 on Bazzite 45.20261207: who made the base, and what it must not bring (VIRTUAL).** The open points of E-060 about the base are done. Version 0.1.8, kernel 7.3.6-ogc4.1, desktop and NVIDIA; the digests of both bases stand only in `lab/bases.sh` ([record](evidence/fixes/real-pc/base/README.md)).

**Done and seen.** (1) The build takes a base only with Universal Blue's signature (`lab/ublue-os.pub`, its hash in `lab/bases.sh`), in the lab and, with the new first step `.github/scripts/base-rule.sh`, in all four jobs on GitHub. A foreign key, a changed key file, an unsigned image, another maker's image and a tag are refused and nothing is built: 16 of 16 ([log](evidence/fixes/real-pc/base/signature.txt)); the same rule with podman 4.9: 5 of 5 ([log](evidence/fixes/real-pc/base/signature-podman49.txt)). (2) The new base lets every user open `/dev/uhid`; in a VM a user without any group typed a letter through it. TGOS puts a file of the same name in its place, so the device belongs to root as in 0.1.7 ([log](evidence/fixes/real-pc/base/uhid-vm.txt)). The owner of a Logitech wheel can use the program `logi-ffb`, which is not in the image, only as root; driver, steering and the force feedback of other games do not need it (read in the source, no wheel tried). (3) New build check `image/build/udev-check.py`: no udev rule may give input devices away or run a program as root for a made-up device; 15 rules of today's base were read and are allowed. It stops both new bases and passes both trial images ([log](evidence/fixes/real-pc/base/udev-check.txt)). Against the real udev 262 it missed nothing in 10,000 random sets of rules; in an earlier version of it the same comparison finds 153 mistakes with 400 sets ([log](evidence/fixes/real-pc/base/udev-compared.txt)). (4) `ujust check-anticheat` only looks now; its options that change the boot entry explain General mode and `ujust tgos-restore-parameters` ([log](evidence/fixes/real-pc/base/recipe.txt)). `rollback-check.py` stops a base in which any recipe, program or TuneD profile may take a protected word away ([log](evidence/fixes/real-pc/base/rollback-check.txt)). (5) `quiet rhgb` of the base stays: with the real bootc 1.17.1, in eleven ways of updating and switching, no word came twice and all 15 protected words stayed ([log](evidence/fixes/real-pc/base/kargs-flows.txt)); `gen-kargs.py` judges such files of later bases. (6) Both trial images build and differ from 0.1.7 only as expected ([log](evidence/fixes/real-pc/base/builds/compared-with-0.1.7.txt)); with the desktop one the update helper's test passes 241 of 241 facts and the GitHub scripts' test 39 of 39. 108 new tests, of which 48 fail on the old code ([log](evidence/fixes/real-pc/base/tests-fail-on-old.txt)); all unit tests: 1918 passed, 4 skipped.

**Not shown:** a run on GitHub, a start of a trial image, a real wheel, a fresh download of a whole base through the check. The last versions of the two build checks are newer than the trial images; they ran on the finished images, and all build steps ran once more on both bases with the final tree ([log](evidence/fixes/real-pc/base/builds/build-steps.txt)). Found on the way: the first versions of `udev-check.py` passed over some 500 rules behind a label, which came out only when the script was read once more; since then the real udev is asked the same questions. Changes to expect: a system made from the disk image (qcow2) starts with the boot picture instead of text from 0.1.8 on; if Universal Blue changes to its second key, the build stops until a person has looked.

## Evidence

- `evidence/fixes/real-pc/base/README.md`: the whole section: results, decisions with their reasons, what went wrong, what is not shown
- `evidence/fixes/real-pc/base/signature.txt`: both bases accepted with Universal Blue's key; foreign key, changed key file, unsigned image, another maker's image and a tag refused, nothing built: 16 of 16
- `evidence/fixes/real-pc/base/signature-podman49.txt`: the same rule and base-rule.sh's refusal with podman 4.9, the version line of GitHub's machines: 5 of 5
- `evidence/fixes/real-pc/base/same-image-id.txt`: the check of the signature does not change the image that is built; a podman build without a base stops: 7 of 7
- `evidence/fixes/real-pc/base/udev-check.txt`: udev-check.py on the old base and 0.1.7 (pass), on both new bases (stopped by exactly one rule) and on both trial images (pass)
- `evidence/fixes/real-pc/base/udev-compared.txt`: 10,000 random sets of rules for 19 devices, judged by udev-check.py and by the real udev 262 in a VM: nothing missed; the script before its last correction fails the same comparison (153 missed in 400 sets)
- `evidence/fixes/real-pc/base/uhid-vm.txt`: in a VM a user without any group types an A through /dev/uhid with the base's rule, and cannot open it with TGOS's file or without any rule
- `evidence/fixes/real-pc/base/wheel-package.txt`: the files and rules of the package logitech-trueforce
- `evidence/fixes/real-pc/base/wheel-driver.txt`: the wheel's driver in the image was built without the file for raw commands that the settings rule would also open
- `evidence/fixes/real-pc/base/recipe.txt`: ujust check-anticheat looks and never changes the boot entry, with any option: 11 of 11 (pkexec and rpm-ostree were stand-ins)
- `evidence/fixes/real-pc/base/rollback-check.txt`: rollback-check.py stops both bases as they come and passes both trial images
- `evidence/fixes/real-pc/base/kargs-flows.txt`: what the real bootc 1.17.1 and ostree 2026.4 do with quiet rhgb in eleven ways of updating and switching
- `evidence/fixes/real-pc/base/kargs-judged.txt`: the resulting lines judged by TGOS's own rules: 15 of 15 protected words, K-6 and the IOMMU list find nothing
- `evidence/fixes/real-pc/base/installer-kargs.txt`: the installer adds only words that are missing (ostree was a stand-in)
- `evidence/fixes/real-pc/base/gen-kargs.txt`: a later base with a worse kernel word stops the build: 11 of 11
- `evidence/fixes/real-pc/base/tests-fail-on-old.txt`: 48 of the 108 new tests fail on the old code; 13 fail with an earlier version of udev-check.py
- `evidence/fixes/real-pc/base/unit-tests.txt`: all unit tests of the shared tree at 11:33 UTC: 1918 passed, 4 skipped
- `evidence/fixes/real-pc/base/builds/build-steps.txt`: all steps of build.sh and bootc container lint with the final tree on both bases (11:34 UTC), no image made of it: pass
- `evidence/fixes/real-pc/base/builds/compared-with-0.1.7.txt`: both trial images against 0.1.7: the same files of TGOS plus the udev file, the same 15 protected words
- `evidence/fixes/real-pc/base/builds/same-files.txt`: the files of this section in both trial images against the tree of 11:26 UTC
- `evidence/fixes/real-pc/base/builds/update-helper.txt`: ujust tgos-updates with the real bootc, ostree and rpm-ostree of the new base: 241 of 241 facts in 28 scenarios
- `evidence/fixes/real-pc/base/builds/github-scripts.txt`: the signing and publishing scripts with the new base as their tools, in the lab: 39 of 39
- `evidence/fixes/real-pc/base/builds/cmdline-words.txt`: the trial image's programs read the same 263 words of the boot line as the list of the section kernel
- `evidence/fixes/real-pc/base/builds/dashboard-needs.txt`: the dashboard's packages are in both new bases and its toolkit can be loaded (no window was opened)