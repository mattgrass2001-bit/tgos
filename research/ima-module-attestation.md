# Which kernel modules did a protected boot load? (feasibility)

Date: 2026-12-22. Experiment E-373, decision [D-133](../docs/decisions.md#d-133) (its list and report built on `dev` in E-374). Level: **UNIT** for the
match of recorded IMA lists with published images (the lists are VIRTUAL lab recordings), **THEORETICAL** for the kernel's
behaviour (read in Linux v7.3's source). Evidence: [evidence/ima-modules/](../evidence/ima-modules/README.md).

## The question

Epic's first requirement ([EAC-1](../docs/requirements-matrix.md)) asks that every kernel module be signed by a key the
vendor trusts. TGOS proves the module signature policy (K-2: `module.sig_enforce=1`, lockdown) and shows the MOK list,
but a verifier cannot tell *which* modules ran: a module signed by an enrolled key, or an older module of the same key
with a known flaw, passes the policy. Windows answers this with its Runtime Driver Attestation Report
([WIN-17](../docs/requirements-matrix.md)); the Linux analogue is IMA's measurement list in PCR 10
([TGOS-IMA-1](../docs/requirements-matrix.md)). The [trust-gap list](../docs/anti-cheat-trust-gap.md) ranks the gap fourth.
The verifier already quotes PCR 10 and replays the list, but uses only its first entry, `boot_aggregate`
([D-007](../docs/decisions.md#d-007)).

## What the kernel records (Linux v7.3, TGOS's kernel build)

Read in v7.3's source (`security/integrity/ima/`, `kernel/module/main.c`, `init/`); the build options are the 0.1.8
kernel's own (`/usr/lib/modules/7.3.6-ogc4.1.fc45.x86_64/config`, [facts](../evidence/ima-modules/sources.md)).

1. **Module files are measured.** Under Secure Boot the IMA architecture policy (`ima_efi.c`) has `measure
   func=KEXEC_KERNEL_CHECK` and `measure func=MODULE_CHECK`, for the boot policy and for any policy loaded later
   (`IMA_DEFAULT_POLICY | IMA_CUSTOM_POLICY`). `finit_module()` reads the file through `kernel_read_file()`, and IMA
   records its path and the SHA-256 of the file as read. For a compressed module that the kernel unpacks
   (`MODULE_INIT_COMPRESSED_FILE`, `CONFIG_MODULE_DECOMPRESS=y`) the digest is collected on the compressed read and kept
   for the later decompressed one, so the list holds the **file's** digest. A file is measured again only when it
   changes. A module that the kernel then refuses (a bad signature) is measured too: an entry is a read for loading,
   not a load.
2. **`init_module()` buffers are not measured by default.** `ima_post_load_data()` measures the buffer as critical data
   (label `modules`, name `init_module`, the buffer's SHA-256) only when a `func=CRITICAL_DATA` rule matches. With this
   kernel's options (`INTEGRITY_MACHINE_KEYRING` and `IMA_KEYRINGS_PERMIT_SIGNED_BY_BUILTIN_OR_SECONDARY`) the
   architecture policy has none: its other branch, not built, would measure only `label=ima_policy`. So root can load a
   signed module from memory without an entry. The kernel parameter `ima_policy=critical_data` adds an unlabelled
   `measure func=CRITICAL_DATA` rule; it then also records `kernel_version` once at start, SELinux's state and policy
   hash when they change, device-mapper tables and IMA policy loads.
3. **The boot rules cannot be replaced unseen by root.** A policy written later must be a file signed by a key of the
   builtin or secondary keyring (`appraise func=POLICY_CHECK appraise_type=imasig`); the secondary keyring includes the
   MOKs (`.machine`). Loading one drops the `ima_policy=critical_data` rule (it is boot-only), and the load is recorded
   (`ima_policy_loaded`) only under the new policy's rules. So a foreign MOK, which the verifier already sees, could
   silence the record; Fedora's and Universal Blue's keys could, and nobody else.
4. **Modules can load before IMA starts.** User-mode helpers are enabled when the initramfs is unpacked
   (`populate_rootfs`, a `rootfs_initcall`), IMA starts at a late initcall (`init_ima`). A built-in driver that calls
   `request_module()` in between runs `/usr/bin/modprobe` from the initramfs, and that module has no entry. Whether TGOS's
   kernel does this on any PC is not known **[UNTESTED]**: compare `/proc/modules` with the list on a protected boot.
5. **`ima_policy=tcb` changes the order.** It puts don't-measure rules for pseudo file systems (proc, sysfs, debugfs,
   securityfs, efivarfs, configfs, cgroup, ...) before the architecture rules; tmpfs only for `FILE_CHECK`. A module file
   cannot be placed on those file systems as far as read, but a verifier that wants a complete list should accept only
   `ima_policy` words it has read.

## What the recorded lists show

The repository holds four IMA lists of TGOS boots, recorded in lab VMs with a software TPM (VIRTUAL): 0.1.8 protected and
General, and a dev build's protected and General boot on the 0.1.7 base's 7.3.5 kernel. Every module file of three
published images was hashed, with every layer's digest checked: 0.1.8 `tgos` (`sha256:f02beaea…`, 5,135 modules: 5,101
from the kernel package and 34 compressed `extra/*.ko.xz` from the base's add-on packages), 0.1.8 `tgos-nvidia` (the same
files plus 5 NVIDIA modules) and 0.1.7 `tgos` (5,134) ([match](../evidence/ima-modules/vector-match.txt)).

- In both 0.1.8 lists, each of the 102 entries after `boot_aggregate` equals the SHA-256 of a module file of 0.1.8's
  image, the compressed file for the `.ko.xz` ones (vhba, v4l2loopback, gcadapter_oc). In both 7.3.5 lists each of the
  102 equals a module file of 0.1.7's image. No other kind of entry occurs: no firmware, no critical data, no
  `init_module`.
- Across kernels nothing matches: 0.1.7's and 0.1.8's module files share no digest, even where the path is the same
  (the in-tree modules are signed with a key made for each build), and each pair of lists matches only its own
  kernel's image.

So on these boots the list named every module read for loading, and a reference set of the release's own module files
would have recognised each one, and only on its own kernel.

## What a verifier could prove, and what not

With a reference list of each release's module files (file digest, and for compressed files also the decompressed
digest, which an `init_module()` buffer would carry), a verifier can say for the TPM-bound part of the list:

- every module the kernel read for loading up to the quote is a file of a listed TGOS release, or it names the ones that
  are not (path and digest);
- with `ima_policy=critical_data` on the measured command line, every `init_module()` buffer too;
- that no IMA policy was loaded (no `ima_policy_loaded` entry).

It cannot prove: modules loaded before IMA started (item 4); loads after the quote; that an entry was loaded rather
than refused; anything on a boot whose PCR 10 is not bound (the seal, D-007). The reference list must come from the
published images, never from the system being judged.

## Ways considered

- **Chosen for a proposal (D-133):** a reference list per kernel build, made by a tool from the published images like
  `tools/bootfiles.py`, and a verifier report that is shown and not counted, as K-11 is (D-121), until a lab run on a
  release shows it whole. `ima_policy=critical_data` on the protected entry, so that `init_module()` is covered; that
  changes the measured command line and is an image change (release thread).
- **Block `init_module()` instead of measuring it:** LoadPin refuses it when enforcing, but the kernel is built without
  it (`CONFIG_SECURITY_LOADPIN` not set). IPE (`CONFIG_SECURITY_IPE=y`) can refuse module loads that are not from a
  checked file, but its policy must be signed by a key in the secondary or platform keyring, which TGOS does not hold.
- **The `ima-modsig` template and the module's signature:** proves who signed a module, not which module: an older
  signed module with a known flaw would pass. It also changes the template the seal reads.
- **A list inside the image:** the system being judged cannot vouch for itself.

## Size

A list for one kernel build holds about 5,100 in-tree modules plus each image's add-on modules: for 0.1.8's two images
5,179 distinct digests (files and unpacked modules), about 340 KB as text, or half that compressed. The list E-374 published, with each module's path, is 602 KB (`data/reference/kernel-modules.json`). A new kernel in the base needs a new list, as it needs new boot-file entries.

## Next

1. Lab case on a protected boot: `/proc/modules` against the list's module names (item 4), and the list with
   `ima_policy=critical_data` (which entries appear, and how many).
2. The reference list tool and the verifier report (D-133): built on `dev` as `tools/kernelmodules.py` and check K-12, shown and not counted (E-374, [record](../evidence/ima-modules/e374/README.md)).
3. `ima_policy=critical_data` on the protected entry, with the release thread.
