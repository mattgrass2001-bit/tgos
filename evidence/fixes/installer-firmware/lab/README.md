# The installer firmware's lab case (KI-06, KI-118, D-114; the release thread's lab run, 2026-12-16)

The lab case of the [record](../README.md#lab-case-for-the-release-thread), from the lab clone of `dev` at 750f390 (E-270's #149 and
E-272's #153 in it), payload `localhost/tgos:dev` (`c999b500dcc9`, dev 750f390, version label `45.20261207-tgos.0.1.8`), the pinned
bootc-image-builder. [e270.sh](e270.sh), [e270.log](e270.log), 19:28 to 19:58 UTC. Levels: a lab build fact (1, 2), VIRTUAL (3). The
script was reviewed before its first run; 7 points, all changed ([review-script.md](review-script.md)); the main one: the builder's
`manifest` has no `--force-repo`, so the manifests come from `build`, stopped once it has saved the manifest. Nothing was published.

## 1. The definitions are bootc-image-builder's own plus the four lines

- A copy of `image/installer/bib-defs` with the four `# TGOS` lines removed ([tgos-lines.txt](tgos-lines.txt)) matches
  `UPSTREAM.sha256`, the SHA-256 of image-builder v89.0.0's own files: all six "OK", exit 0 ([upstream-sha256-check.txt](upstream-sha256-check.txt)).
- Four manifests of the anaconda-iso build with image-iso.sh's `--force-repo` arguments and the interactive config, in this order: B
  (no switch), A (the copy, through `IMAGE_BUILDER_EXPERIMENTAL=yamldir`), C (the real `bib-defs`, a positive control), B2 (no switch)
  ([manifest-compare.txt](manifest-compare.txt), the logs [B](manifest-B.log), [A](manifest-A.log), [C](manifest-C.log),
  [B2](manifest-B2.log)). A and C logged the override, B and B2 did not.
- **A equals B** except one leaf, which also differs between B and B2: the ISO's random volume id (`.../options/volid`). **C differs from
  B** in 913 leaves; its package list has the four firmware packages (`amd-gpu-firmware`, `intel-gpu-firmware`, `mt7xxx-firmware`,
  `nvidia-gpu-firmware`, 20261124-1.fc45), B's has none. So the four lines are the only difference that reaches the build.

## 2. The ISOs

`lab/image-iso.sh --iso --iso-unattended --out $LAB_IMAGES/e270-dev-750f390` (`EVID` in [iso-evidence/](iso-evidence/)): exit 0 after
577 s; **both ISOs passed `check_installer_firmware`** ([firmware-report-excerpt.txt](firmware-report-excerpt.txt), the reports in
iso-evidence/). Sizes ([sizes.txt](sizes.txt), [out-files.txt](out-files.txt)):

| File | This build | 0.1.8 | Change |
|---|---|---|---|
| interactive ISO | 6,685,982,720 | 6,214,385,664 | +471.6 MB (+7.6 %) |
| LAB unattended ISO | 6,685,814,784 | 6,214,234,112 | +471.6 MB (+7.6 %) |
| `images/pxeboot/initrd.img` | 269,867,276 | 126,701,912 | +143.2 MB (+113 %) |
| `images/install.img` | 1,372,766,208 | 1,044,692,992 | +328.1 MB (+31 %) |

- install.img: firmware files for amdgpu 593, radeon 148, i915 124, xe 14, NVIDIA 224, MediaTek Wi-Fi 4; the four packages present;
  MediaTek drivers `mt7921e mt7921s mt7921u mt7925e mt7925u`.
- initrd: firmware files for amdgpu 558, radeon 148, i915 46, xe 10, NVIDIA 222. **Its MediaTek Wi-Fi driver is `mt7921s` only**
  (neither `mt7921e` nor `mt7925e`), and it holds 4 MediaTek firmware files (`WIFI_MT7961_*` and `WIFI_MT7902_*`, [initrd-mediatek.txt](initrd-mediatek.txt)).
- The ISOs stay in the lab's image folder, unpublished.

## 3. A VM install of the unattended ISO (VIRTUAL)

`lab/image-install-test.sh` ([install/](install/)): a new `tgos-iso` VM (64 GB, Secure Boot on with Microsoft's keys only, a software
TPM, a vIOMMU). The installer ran and powered the VM off after 1131 s; at the first start MokManager asked for the queued Universal
Blue key and the test confirmed it; ssh answered 21 s later. The installed system: the protected entry, `lockdown=integrity`, the
General entry present, the update source `ghcr.io/mattgrass2001-bit/tgos:stable` signed. The test then stopped at its attestation step:
no lab verifier was running, so its key request returned nothing (the traceback is at the end of [e270.log](e270.log)). **`tgos
status` was taken by hand in a second start of the installed VM:** `met_on_virtual_tpm` (exit 3); TPM-1 and VIRT-1 warn (a virtual
TPM, kvm); K-11 fails and is not counted, as on every current release ([tgos-iso-status.json](install/tgos-iso-status.json)).

## Not shown

A real PC: the interactive ISO without "GPU failed to initialize" and at the screen's own resolution, and a MediaTek Wi-Fi card in the
installer (step 4 of the lab case, the owner's); a remote attestation of the installed VM (no verifier was started).
