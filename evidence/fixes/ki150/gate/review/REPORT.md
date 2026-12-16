# Review of E-254 (kernel build-option gate for D-125), f88f396 vs 45c4dd8

Result: I could not break the gate on its main claim. I found no Linux 7.x x86-64 Kconfig option outside the gate that
lets a kernel started without an initrd reach user space or take unmeasured parameters, and no parser difference that
makes it accept a config Kconfig would read as bad. Findings below are low or info. Tests: 105 passed in
tests/test_kernel_config_gate.py and tests/test_boot_files.py. Probes: probes/probe1.py (text rule) and
probes/probe_registry.py (in-memory fake registry), both run as `python3 -I <probe> <tree copy>`.

## RG-1 (medium-low) The registry path reads only labelled layers; a later layer can replace the config
tools/bootfiles.py `registry_boot_files` reads `usr/lib/modules/<v>/config` only from layers whose history names
`rpm/kernel-core` or `initramfs.img`. In an OCI image a later, unlabelled layer overrides a file of an earlier one (or
whites it out). Probe: labelled layer with vmlinuz, initramfs.img and a good config, then an unlabelled layer with a bad
config (`CONFIG_CMDLINE_BOOL=y`): `registry_boot_files` returns `kernel_config_problems == []`, so `add` publishes it.
The same limit already holds for vmlinuz. Both stay unexposed only because the vmlinuz hash binds the kernel and the
config comes from the same RPM, and because TGOS's own build runs check_image_root on the final root. A base that
re-layers `config` without changing vmlinuz would pass `add` and fail the build (fail-closed later, not a silent pass).
Fix: state it in the tool's docstring/docs, or scan unlabelled layers for any `usr/lib/modules/*/config` or whiteout
(`.wh.config`) and refuse when one is found.

## RG-2 (low) "Kconfig names every visible option" is only enforced for four options
The comment says a file that does not name the options is not taken. But KERNEL_CONFIG_ABSENT keys
(`CONFIG_BOOT_CONFIG_EMBED`, `..._EMBED_FILE`, `CONFIG_CMDLINE`, `CONFIG_CMDLINE_OVERRIDE`) are only refused when set.
`BOOT_CONFIG_EMBED` has no "is not set" requirement. Probe: the fixture without the line
`# CONFIG_BOOT_CONFIG_EMBED is not set`, or a 4-line config (X86_64, BLK_DEV_INITRD, INITRAMFS_SOURCE="", CMDLINE_BOOL
off), gives `[]`. A real Kconfig file always has the line, so this matters only for a stripped or hand-written file.
Fix: require `# CONFIG_BOOT_CONFIG_EMBED is not set` whenever `CONFIG_BOOT_CONFIG=y` (EMBED depends on BOOT_CONFIG,
init/Kconfig), or require the config to hold some count of lines. Also add a test: the fixture minus that line.

## RG-3 (info) The config file is a record, not proof about vmlinuz
Nothing ties `config` to the bytes of `vmlinuz` except that both come from one kernel-core RPM. A repack that swaps
vmlinuz but keeps the old config passes the config gate; the vmlinuz hash is then new and must be added by hand, which
is the point of review. If CONFIG_IKCONFIG is on in the Bazzite kernel (I did not check), the gzip'd config inside
vmlinuz could be compared to the file; otherwise leave as documented.

## RG-4 (info) Kernel options checked against kernel source (master, as fetched from raw.githubusercontent.com)
No missing option found. Read: usr/Kconfig (INITRAMFS_SOURCE; INITRAMFS_FORCE depends on CMDLINE_EXTEND||CMDLINE_FORCE,
which x86 does not have), init/Kconfig (BOOT_CONFIG, BOOT_CONFIG_FORCE, BOOT_CONFIG_EMBED, EMBED_FILE,
CMDLINE_FROM_BOOTCONFIG which depends on EMBED_FILE != "" and so on EMBED), arch/x86/Kconfig and
arch/x86/kernel/setup.c (CMDLINE_BOOL, CMDLINE, CMDLINE_OVERRIDE, CMDLINE_FROM_BOOTCONFIG are the only built-in
parameter routes), init/main.c (bootconfig is read only from the initrd or the embedded blob), block/early-lookup.c
(the kernel resolves only /dev names, major:minor, PARTUUID= and PARTLABEL=, so root=UUID=/LABEL= really needs
user space), init/do_mounts.c. Fedora/Bazzite set none of the dangerous ones (real configs: evidence/fixes/ki150/gate/).
Caveat for the argument, not the gate: if GRUB or another loader enters the kernel through its EFI stub, the stub
(drivers/firmware/efi/libstub/x86-stub.c, `efi_load_initrd`) accepts an initrd from a LINUX_EFI_INITRD_MEDIA_GUID
LoadFile2 handle that any earlier EFI program could have installed. No build option controls it (it is in the stub, which
Fedora builds). D-125 assumes GRUB's own Linux loader (boot-protocol entry, initrd from the measured `initrd` command);
if a newer GRUB enters through the stub, that assumption is worth a line in D-125. [UNTESTED: which GRUB entry Fedora
45's GRUB uses.]

## RG-5 (info) Parser: gate is stricter than Kconfig in every case I tried
Against scripts/kconfig/confdata.c: Kconfig splits on "\n" only, `str.splitlines()` also splits on \x0b \x0c \x1c-\x1e
\x85    ; the extra splits can only add lines the gate reads (probe: `...INITRAMFS_SOURCE="" CONFIG_CMDLINE_OVERRIDE=y`
is refused, `# CONFIG_BOOT_CONFIG_EMBED is not set\x0cCONFIG_BOOT_CONFIG_EMBED=y` is refused as named twice). A line
Kconfig reads as a comment can make the gate refuse (false refusal, safe). Trailing blanks, a BOM on a required line,
`#x CONFIG_...`, CRLF-with-text and NUL bytes all lead to a refusal or to the same reading. `=m` is refused. I found no
input where the gate says "off" and Kconfig says "on".

## RG-6 (low) check_image_root only checks kernels that have both vmlinuz and initramfs.img
`image_boot_files` skips a `/usr/lib/modules/<v>/` that has a vmlinuz but no `initramfs.img`, so its config is never
read. K-10's list never matches it either (it needs an initrd digest), so it cannot become a published pair; the gap is
only that the build does not name it. Also the lstrip("./") in the registry reader treats `.usr/...` as `usr/...`
(pre-existing); with config it can only add a refusal (probe), not hide one, because a second config raises "in two
labelled layers".

## RG-7 (low) Tests
- `test_the_build_gate_reads_the_kernel_config_through_check_image_root` greps the source text of check_image_root and
  build.sh; it passes if the string is in a comment. Behaviour is covered by the other check_image_root tests, so this
  is redundant rather than wrong. Suggest asserting through a call with a bad config in a root only.
- The fixture holds only the 9 relevant lines, so no test runs the rule over a full 300 KB file; that is covered only by
  evidence/fixes/ki150/gate/real-configs.txt. Suggest one test that reads a real config if the repo can hold it, or a
  generated 300 KB file with many unrelated lines to guard against a regex slowdown (my probe: no problem seen,
  patterns are linear).
- Mutants I thought through (drop `named twice`, drop EMBED_FILE, drop symlink check, drop size limit) are each caught by
  a named test; I did not run mutation tooling.

## Registry path results (probes/probe_registry.py)
Good config: `[]`. Duplicate config (bad then good) in one labelled layer: SystemExit "in two labelled layers" (fail
closed). Hard-link or directory `config`: refused "no regular file". Config only in an unlabelled layer: refused "no
config next to vmlinuz". Bad config for another kernel version with no vmlinuz: ignored (correct). Bad config in a later
unlabelled layer: accepted (RG-1).
