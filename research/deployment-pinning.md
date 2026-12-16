# Pinning the installed deployment without waiting for upstream (feasibility)

Date: 2026-12-15. Experiment E-230, decision [D-115](../docs/decisions.md#d-115) (proposed). Level: **THEORETICAL** for the
design. The facts about 0.1.8 were read from its published image in the registry, not from a boot. Evidence:
[evidence/pinning/](../evidence/pinning/README.md).

## The question

Threat-model risk [R10](../docs/threat-model.md#r10--the-deployment-is-not-pinned-and-userspace-and-etc-are-not-measured--open):
measured boot ends at the initrd. Since 0.1.9 (on `dev`) K-10 pins the kernel and the initrd of a published release on TGOS
protected boots ([D-106](../docs/decisions.md#d-106)). What the initrd then mounts as `/usr` is not pinned: any image
built on a listed Bazzite base boots the same kernel and initrd and passes K-10. The planned remedy was upstream work: a
sealed composefs image whose digest a signed UKI carries. The owner asked for a way that TGOS can build itself.

## What 0.1.8 has today

Read from `ghcr.io/mattgrass2001-bit/tgos@sha256:f02beaea…` (the 0.1.8 `tgos` image) and the upstream sources
([facts](../evidence/pinning/initrd-0.1.8-tgos.txt), [sources](../evidence/pinning/upstream-sources.txt)):

1. **composefs is on, fs-verity is off.** The initrd's `/usr/lib/ostree/prepare-root.conf` says `[composefs] enabled = yes`.
   In that mode overlayfs does not check the files behind the composefs image, and ostree writes a file's fs-verity digest
   into the image only if that file already has fs-verity on disk. So root can change a file of `/usr` in
   `/ostree/repo/objects` and the next boot uses it. The image's digest pins neither file contents nor is it the same on
   two PCs.
2. **The command line cannot switch verity on.** `ostree.prepare-root.composefs=` takes `signed`, `yes`, `no` or `maybe`;
   `verity` is refused. `signed` from the command line loads no public key, because keys are loaded only when the config
   file says `signed`: such a boot fails (an assertion, or "no signatures"), it does not pin. `no` switches composefs off,
   and `yes` or `maybe` leave a `verity` from the config in force. Every real pin therefore needs an initramfs that TGOS
   builds. Today TGOS boots Bazzite's initramfs unchanged, and `image/build/build.sh` stops if it changes. These rules
   are read from ostree's current source; the 0.1.8 binary (ostree 2026.4) carries the same messages.
3. **The measuring tools are already in the initrd.** It contains `systemd-pcrextend`, `systemd-pcrphase-initrd.service`,
   `tpm2.target`, the `tpm2` tools and the tss2 libraries. `systemd-pcrphase-initrd.service` extends PCR 11 with
   `enter-initrd` and, at the switch to the real root, `leave-initrd`. It runs only when `ConditionSecurity=measured-os`
   holds. On a GRUB boot that is the command-line switch `systemd.tpm2_measured_os=1` (systemd v261). If it fails, the PC
   restarts (`FailureAction=reboot-force`). Without a TPM it measures nothing and goes on (`--graceful`). It is the
   initrd's only measuring unit. The same switch starts these units in the real root:
   - `sysinit`, `ready`, `shutdown` and `final` into PCR 11;
   - the machine ID, the root file system and the product ID into PCR 15;
   - logins into an NvPCR.
   The agent already quotes PCRs 0 to 15. The initrd has no `sha256sum` and no `fsverity` program.
4. **The initrd's emergency shell asks for no password.** The initrd's `/etc/passwd` has an empty password field for
   root, so sulogin starts the shell for any answer. `ostree-prepare-root.service` has `OnFailure=emergency.target`
   (`OnFailureJobMode=isolate`). Its `emergency.service`, a hard link of `rescue.service`, runs `dracut-emergency`, and
   `rd.shell` is on unless the command line says otherwise. So disk state that nothing measures can reach a root shell in
   the initrd: for example a missing `.ostree.cfs` file. The measured PCRs are then still those of a genuine boot, and
   the boot goes on when the shell exits. This is THEORETICAL: it was read from the files and the sources,
   and not tried. Today it gives nothing that runtime root lacks; [D-040](../docs/decisions.md#d-040) reasoned the same
   way about the shell words. Any pin that is measured in the initrd must close it.
5. **TGOS images are derived images.** Two TGOS layers sit on Bazzite's chunked image, so the PC builds the ostree commit
   itself when it pulls an update. No signature can exist on that commit unless TGOS re-packs each image as a signed
   ostree commit.

## The options

| Option | What it pins | Why not, or why |
|---|---|---|
| **A. Signed composefs with a per-build key** (ostree's transient-key recipe): a TGOS initramfs with `enabled = signed` and a public key made for that build | `/usr`, through K-10: the pinned initrd boots only the commit signed with its own key | **Rejected for now.** The config applies to every boot of the deployment, so a deployment with rpm-ostree layered packages would not boot at all, not even in General mode. It also needs a new release pipeline that re-packs and signs every image. |
| **B. Measured composefs** (chosen, D-115): a TGOS initramfs that requires fs-verity on protected boots and measures the mounted image's digest into PCR 11 between `enter-initrd` and `leave-initrd` | `/usr` on protected boots, through the TPM quote and a list of published digests | Fails closed in the verifier, not at boot: a layered or changed deployment gives an unknown digest. General-mode boots do not change. Uses only upstream tools that are already in the initrd. |
| C. bootc's composefs-native backend and a UKI (`composefs=` in a measured command line) | `/usr` and the boot files | Upstream's target. It needs a fresh install, has no rpm-ostree layering, and is still experimental. A signed UKI was rejected ([D-019](../docs/decisions.md#d-019)). Watch it. |
| D. IMA `ima_policy=tcb` | Every executed file and every file root reads | **Rejected.** IMA would hash each game file on first use. The log would grow with every file, and it would carry home-directory paths to the verifier. |

## Option B in detail

What TGOS would add, all in its own image build:

1. **Its own initramfs.** Bazzite's dracut configuration plus one TGOS module. K-10's list then names TGOS's initrd
   instead of Bazzite's. The build check in `build.sh` section 8b changes from "the boot payload is unchanged" to "the kernel
   is unchanged and the initrd is the one this build made". If dracut's `--reproducible` gives the same bytes from the same
   inputs, CI can publish the digest.
2. **Digests at deploy time, enforcement only on protected boots.**
   - The image's own `/usr/lib/ostree/prepare-root.conf` says `enabled = verity`. ostree reads the new deployment's file
     when it deploys, and then computes every file's fs-verity digest from its content. So the `.ostree.cfs` image
     carries all digests and does not depend on the PC's state.
   - The initrd gets its own copy of that file with Bazzite's `enabled = yes`, so General-mode boots do not change.
   - With `tgos.mode=protected`, a small step before `ostree-prepare-root.service` writes `/etc/ostree/prepare-root.conf`
     in the initrd's memory: `[composefs] enabled = verity` and `[sysroot] readonly = true`. That file replaces the one
     in `/usr/lib` (fact 2).
   - overlayfs then checks each file of `/usr` when it is opened: a file whose fs-verity digest differs, or whose object
     has no fs-verity, cannot be read (EIO). The check happens on first use, not at boot, and covers only files with
     content.
   - Verity mode does **not** check the `.ostree.cfs` image itself. Only signed mode does. The image is pinned by the
     measurement alone.
3. **The measurement.** `tgos-measure-deployment.service`:
   - Order: `After=ostree-prepare-root.service systemd-pcrphase-initrd.service`, `Before=initrd-switch-root.target`,
     `WantedBy=initrd.target`; a oneshot with `RemainAfterExit=yes`.
   - It runs under the same `measured-os` condition and with `FailureAction=reboot-force`. With no TPM it measures
     nothing and goes on (`--graceful`, as systemd's barrier); K-11 then has no event and fails.
   - It computes the fs-verity digest of the deployment's `.ostree.cfs` from the file's content (`fsverity digest`, which
     the module installs). This works whether or not the file has fs-verity.
   - It calls `systemd-pcrextend tgos-deployment:composefs-verity:sha256:<digest>`. This goes into PCR 11 and is logged
     in `/run/log/systemd/tpm2-measure.log`.
   - It first reads prepare-root's own record of the boot (`/run/ostree-booted`). If composefs is not mounted, or is
     mounted without verity, it measures `tgos-deployment:unpinned` instead.
4. **The emergency path caps PCR 11.** Drop-ins for `emergency.service`, `rescue.service` and `dracut-emergency.service`
   first extend PCR 11 with `tgos-emergency`; after that, no later value is right. The shell stays, so a user can still
   repair a broken boot, which is then `not_met`. `rd.shell=0` in the initrd would not help, because a word on the
   command line overrides it, and `rd.break` opens the shell anyway. K-6 is the control for the command line.
5. **The protected entry** gets `systemd.tpm2_measured_os=1`. K-6 already counts `rd.shell`, `rd.break`, the debug
   shells and the unit words there. It must also count these words:
   - `ostree.prepare-root.composefs=`;
   - `composefs=` and `composefs.digest=`, which start bootc's own root setup in the 0.1.8 initrd;
   - `systemd.tpm2_measured_os=` with any value other than the entry's own. A later `=0` would skip every
     measurement; K-11 would fail anyway.
6. **The verifier** gets a new check, working name K-11. It runs on protected boots only, like K-10.
   - It replays PCR 11 from the log records the agent sends. The agent sends only PCR 11's records, because PCR 15's
     records carry the machine ID.
   - The sequence must be exactly `enter-initrd`, the TGOS event and `leave-initrd`, then systemd's real-root phases.
   - The emergency path cannot meet that: isolating `emergency.target` stops the barrier unit, which measures
     `leave-initrd` before the shell starts. When the shell exits, `enter-initrd` comes a second time.
   - Root can extend PCR 11 after the boot, but only after `leave-initrd`.
   - The digest must be one that a release published, in a list beside `boot-files.json`. The PC and the verifier need
     the list of the version that booted.
   - K-11 is shown and not counted until it has run on a real PC. Counting it needs a decision.
   - Built on `dev` (E-240, [D-121](../docs/decisions.md#d-121)): `src/tgos/policy/deployment.py` reads the
     prototype's word, `tgos-deployment:composefs-verity:cfs-sha256:<hex>`. K-10 checks digests, not that an initrd
     measures, so K-11 passes only for an initrd whose `boot-files.json` entry a lab run marked `pins_deployment`. The
     module must therefore not measure with `--graceful` on protected boots: a TPM it cannot reach must stop the boot,
     or PCR 11 stays zero for root (review RV40-1).
7. **Migration.** Bazzite's ostree objects have no fs-verity.
   - Before a protected boot can use option B, fs-verity must be switched on for every object of the booted deployment.
   - The repository needs `[ex-integrity] fsverity=yes`, so that new objects get it too. That works on btrfs, Bazzite's
     default file system.
   - Deployments of releases before this design keep their own initrd. They boot as before, measure nothing, and K-11
     fails on them.
   - `tgos mode protected` must check all of this first. A protected boot without it shows read errors (EIO) in place of
     the game. General mode stays the default boot entry.

What stays open:
- `/etc` and `/var`: a root process can still change configuration for the next boot (R10).
- Runtime root after the boot.
- A PC with layered packages: its digest is unknown. Whether Protected Gaming Mode may allow that is the owner's call.

## Questions the prototype must answer (in the lab VM, in this order)

1. Does a dracut rebuild with Bazzite's options reproduce Bazzite's initramfs byte for byte? With TGOS's module, is it the
   same on two builds?
2. Is the `.ostree.cfs` digest the same on two VMs that deploy the same image? Try a fresh install and an update from an
   older version, with the image's own `prepare-root.conf` asking for verity at deploy time. Can CI compute the digest from
   the image alone?
3. How long does switching fs-verity on for a Bazzite install's objects take? Do the older deployments still boot? Do
   rpm-ostree and bootc keep fs-verity on new objects?
4. Does `systemd.tpm2_measured_os=1` run the PCR 11 phases on a GRUB boot, in the order the unit files say? Does the
   TGOS event land between `enter-initrd` and `leave-initrd`? How long does a PC without a TPM wait for `tpm2.target`?
5. The attacks, each of which must give `not_met` or a boot that stops:
   - change one object file (first read fails);
   - exchange `.ostree.cfs`;
   - delete `.ostree.cfs` to reach the emergency shell, exit it, and read the log: `tgos-emergency` and a second
     `enter-initrd` must be there;
   - mask the TGOS unit from the command line;
   - add `composefs=` or `ostree.prepare-root.composefs=no`;
   - extend PCR 11 after the boot.

## What the lab VM answered (E-231, VIRTUAL, 2026-12-16)

The prototype (d1476ef), then the changes it led to, in the lab VM on the owner's PC. Records: the release thread's E-231
evidence (`evidence/pinning/E-231/`, its own pull request). The built change is E-258 ([D-115](../docs/decisions.md#d-115)).

1. Bazzite's dracut procedure with `tgos-pin` gave the same initramfs in every build of one commit: three desktop builds
   (`4742f54a…`) and two NVIDIA builds (`8a4f3399…`). The images differed only in two dracut logs that named dracut's
   temporary folder; the built change keeps those logs out of the image.
2. A fresh install (a bootc-built disk image) and an updated VM of the same image had byte-identical `.ostree.cfs` files
   (SHA-256 `1072df52…`, 56,352,768 bytes; `composefs-info dump`: 274,578 entries, none different). Their ostree commits
   differed, in metadata only (origin and manifest digest; the content checksum is the same), and neither carries
   `ostree.composefs.digest.v0`: so one digest per image, and K-11 keys on the `.ostree.cfs` digest, not the commit. The
   fresh install had fs-verity on its objects and `.ostree.cfs` already (bootc's install, `fsverity=true`), on btrfs.
   (Step 6; the records follow from the release thread.)
3. `ostree config set ex-integrity.fsverity maybe` and `ostree admin post-copy` gave fs-verity to all 245,935 objects and
   both `.ostree.cfs` in 7.6 minutes, with 1.19 GB (7.5 %) more disk use. The older deployment still started. New
   objects get fs-verity only while the setting stays. Without fs-verity on the objects, a protected start that required it
   stopped at `/sbin/init` (case A).
4. `systemd.tpm2_measured_os=1` ran the PCR 11 phases on a GRUB start, and the TGOS word sat between `enter-initrd` and
   `leave-initrd`; its digest was the booted `.ostree.cfs`'s SHA-256, and the replayed log equalled the TPM's PCR 11.
   The same switch also started `systemd-tpm2-setup-early` and `systemd-tpm2-setup` (case 5b's console), which make an
   SRK and an EK persistent and allocate NV indexes on a TPM that Windows shares. So the built change keeps systemd's
   measured-OS mode off and forces measuring in its own units only (review B1, D-115 "As built").
5. A changed copy of an object file, without fs-verity: read errors on the protected start, the changed file on a
   General start. An older `.ostree.cfs` (0.1.8's) in place of the booted one: the start stopped. A renamed `.ostree.cfs`: `tgos-emergency` in PCR 11, then dracut's
   emergency shell, which needs no password in the initrd. The unit masked by `rd.systemd.mask`: no word; only K-6 catches
   the parameter. A hand extension after the start: the word appears a second time, after `ready`, which K-11 refuses.
   Without a TPM both units went on; the built change measures with `--graceful` only where the firmware has no TPM 2.0.
   A layered package (`cowsay`) installed and started with `verity=require`.

The lab runs on the owner's PC: one VM at a time, within the 8 GB cap. The image build (`image/`) and the
update and install code belong to other threads; the steps that touch them are agreed with those threads first.
