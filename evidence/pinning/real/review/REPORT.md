# Review of wip/d115-real (D-115)

No high findings. Tests: [test_rp.py](test_rp.py) (both fail on the current code). The 82 repository tests pass.

## Findings

RP-1 (medium, unverified) tgos-verity-migrate: `ostree config set` on a read-only /sysroot.
image/files/usr/libexec/tgos/tgos-verity-migrate:115. `ostree admin ...` remounts /sysroot writable in its own mount
namespace. Plain `ostree config set --repo=/sysroot/ostree/repo` does not. With `[sysroot] readonly = true` /sysroot is a
read-only bind, so the set may fail with EROFS. The unit then exits 1 at every start and the PC is never migrated (never
pinned, K-11 stays "not pinned"; fail-safe, but the feature is dead). The lab ran the migration by hand
(evidence/pinning/real/README.md, "Not shown"), so the unit itself was never run on a booted image.
Test: no test. It needs a real ostree and a read-only mount. Fix: run the `config set` inside `unshare -m` after
`mount -o remount,rw /sysroot`, or write the key through an `ostree admin` path.

RP-2 (low) tgos-pcr-cap.sh:15-20 reads `systemd.tpm2_measured_os` case-sensitively and with underscores only.
systemd's parse_boolean is case-insensitive (`=ON`, `=YES`) and treats `-` and `_` alike in keys. On such a spelling
(or any invalid value, which resets `measured` to 0) the cap takes the graceful branch (line 27). A failed extension is
then ignored on a boot that systemd treats as measured, and the shell starts with PCR 11 uncapped. The protected entry
writes `=1`, and the command line is measured (PCR 8, K-6), so this is low.
Test: test_rp2_cap_ignores_case_and_dash_spellings_systemd_accepts.

RP-3 (low/medium) tgos-verity-migrate:102-133: a file system without fs-verity (ext4 without the `verity` feature, the
mkfs default) answers ENODATA, which the code reads as "missing". Every start sets the config key, if absent, and runs a
full `ostree admin post-copy`. The lab measured that at 7.6 minutes and 245,935 objects, at idle priority. Nothing records
the "unsupported" outcome, so the full scan repeats at every boot. It also holds the sysroot lock for minutes, so
rpm-ostree and bootc updates can fail with a lock error early after each boot.
Test: test_rp3_unsupported_fs_reruns_post_copy_every_start. Fix: after a post-copy that leaves "missing", write a stamp
under /var/lib/tgos keyed to the deployment, or probe once with FS_IOC_ENABLE_VERITY on a scratch file.

RP-4 (low) tgos-pcr-cap.conf / service: when an emergency or rescue shell is needed before udev has created /dev/tpmrm0
(for example `rd.break=pre-udev`, or udev itself failing), `systemd-pcrextend` fails. On a measured boot with a TPM2
table the shell then does not start. This is the chosen fail-closed behaviour (KI-151). It means no recovery shell in that
window. No test.

RP-5 (low) lab/release_judge.py:182-198. The regex needs the kernel version to match `[^/\s]+`, and `found[kver][kind]`
keeps the last line. Two `image:` lines for one kernel, or a second kernel directory whose name has whitespace, are ignored
or overwritten. The evidence is produced by lab/image-build.sh, so this is not exploitable in practice. The judge also
trusts the image's own record file: a later build step that changes initramfs.img together with the record would pass.
Hardening: require exactly one `image:` line and one `record:` line. No test.

## Checked and found sound

- Word truthfulness. `composefs-verity` is derived from the observed `verity=require` in the overlay's super-options of
  the last /sysroot mount, not from the pin decision. A `yes` or `maybe` mount shows no `verity=` and gives `composefs`
  (conservative). A missing digest under `verity=require` gives EIO, so the boot stops rather than lying.
  Both scripts take the first `ostree=` word, as ostree-prepare-root does. pin-config reads `/sysroot$target` before the
  pivot, and the measurement reads `/sysroot/sysroot$target` after it, with `readlink -e` and a path-shape check.
  The `ostree.prepare-root.composefs=` karg gives "unpinned".
- mountinfo parsing: `read -r _ _ _ _ mnt _ rest` and `${fs#* - }` work with and without optional fields. The last
  /sysroot line wins, and a non-overlay line resets `mode`. `set -f` is on, `set --` is safe, and the loop is not a
  subshell. /sysroot has no escape characters.
- Word splitting: default IFS, `set -f`, and the `[![:print:]]` guard (tab, newline and 8-bit bytes give "unpinned").
  `exec` in `measure()` and `||` after `$(...)` behave correctly under `set -u`.
- Units: pin-config (After=sysroot.mount, Before=ostree-prepare-root, pulled in by initrd-root-fs.target) and
  measure (After=ostree-prepare-root and pcrphase-initrd, wanted by initrd.target) order correctly, with no cycle seen. The
  stop order puts measure's word before leave-initrd. The cap exits 0 on every path where it is not required, so it cannot
  fail on General boots.
- Config files: the base's initrd config is the same 52 bytes as TGOS's initrd config, so no key is lost. The "last file wins"
  note matches upstream-sources.txt. module-setup removes the /etc file, `command install` avoids the recursion, and
  check() returns 255.
- Migrate: the FS_IOC_MEASURE_VERITY number (0xC0046686) and struct size are right. ENODATA, ENOTTY, EOPNOTSUPP and
  EINVAL are mapped sensibly. A killed run is safe because the composefs images come last and `config set` is atomic.
  The ostree `deploy`/`finalize-staged` path writes the image under the new deployment's `enabled = verity`, so an
  update keeps digests. A rollback to 0.1.8 uses the old initrd, which requires nothing.
- build.sh and build-initramfs.sh: the variables are `:?` guarded and the stdout/stderr split is right. The os-release
  trap restores the file. The fingerprint exclusion is limited to files named initramfs.img. The boot-files heredoc runs
  before the check_image_root step. own_initramfs_entries requires the same kernel hashes, skips withdrawn kernels and
  initrds already listed, and its entry name cannot be mistaken for a release.
- release_judge accepts only 'C' for one kernel's directory and initramfs.img, and only when the image and record digests
  are equal. A missing record or file gives [].
