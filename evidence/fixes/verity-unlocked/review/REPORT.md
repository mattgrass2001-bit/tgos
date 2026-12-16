# Review of E-263 (ea8e36f on 72d79ba): tgos-verity-migrate timer + unlocked fs-verity walk

No high finding. Nothing was run as root, mounted or unshared. Unit tests run: `tests/test_verity_migrate.py` 38 passed.
`systemd-analyze verify --man=no` (systemd 255 here) on copies of the service and timer: only the missing ExecStart program.

## Answers to the questions

1. **Request is right and equals ostree's.** `_ostree_fsverity_enable` (ostree-repo-verity.c:100-111): version 1, SHA-256,
   block_size 4096, salt_size 0, salt_ptr 0, sig 0. Helper: `FS_IOC_ENABLE_VERITY = (1<<30)|(128<<16)|('f'<<8)|133 = 0x40806685`
   (_IOW('f',133,struct fsverity_enable_arg), 128 bytes); `struct.pack("=IIIIQIIQ88x", 1,1,4096,0,0,0,0,0)` puts salt_ptr at 16,
   sig_size 24, reserved1 28, sig_ptr 32, reserved2[11] 40..128: correct. Post-copy (ostree-sysroot-cleanup.c:640-657 ->
   ostree-repo-verity.c:213-247) uses the same call with `allow_existing=TRUE`, so digests agree and `EEXIST` after the walk is fine.
   Note post-copy also touches `.commit/.dirtree/.dirmeta` loose objects (all loose types), which the walk (`.file` only) leaves to it.
2. **Walk safety.** Links: `objects` and each fan-out dir opened `O_NOFOLLOW|O_DIRECTORY`, objects `O_NOFOLLOW` + `S_ISREG`; bare-mode
   symlink objects give ELOOP and are skipped. Hard links out of the repository would also gain verity, exactly as with post-copy.
   Races with pull/prune: ENOENT skipped; objects are linked whole (see RE263-2 for the one exception). Mount namespace: the
   remount is `MS_REMOUNT` without `MS_BIND`, the same call as ostree's (ot-main.c:403); mount-flag changes are per mount-namespace
   copy and `--make-rprivate /` stops propagation. The superblock is already rw (RP-1/E-231 review b0 says so), so the host's
   read-only bind mount is untouched. (If /sysroot were ever a read-only *superblock*, the remount would flip it for the host;
   ostree has the same property.) `os.unshare` in the single-threaded main process is fine (CLONE_NEWNS needs no shared fs_struct;
   Python 3.12+, here 3.13; AttributeError is caught). Afterwards post-copy runs inside the namespace and does its own unshare/remount: harmless.
3. **Units.** Timer fires once per boot (only OnBootSec; relative to kernel boot, not userspace). If it fires while
   greenboot-healthcheck is still activating, the queued start job waits for it (After= against a unit with a pending job).
   If greenboot/tuned are absent, After= on a nonexistent unit is ignored; boot-complete.target is a systemd unit and was reached
   in the existing boot logs. No cycle: nothing orders the service Before=anything and nothing Wants= it. But see RE263-3.
   MemoryHigh=512M: post-copy's anonymous memory (hash set of ~246k objects) is well under it; only clean cache is throttled. No
   thrashing expected; see RE263-7 for the claim made about it.
4. **Tests.** Mostly real (planted faults, 8 fail on old code). Gaps: RE263-6.
5. **Doc overclaims:** RE263-1, -2, -7.

## Findings

### RE263-3 (medium) service ordering: runs at a start whose greenboot check FAILED
`image/files/usr/lib/systemd/system/tgos-verity-migrate.service:10` (`After=local-fs.target boot-complete.target greenboot-healthcheck.service ...`).
`After=` only orders. If the check fails, boot-complete.target fails, but the migration still starts when the failed job ends and
post-copy takes the sysroot lock; greenboot's rollback/reboot path (`bootc`/`rpm-ostree` calls) then waits for it: the very
failure E-263 is meant to remove, at the moment (first start after an update) where it matters most. Also pointless: a start that is
about to be rolled back should not migrate. (I could not read greenboot's units here; the wiring "healthcheck failure -> redboot
services" is from knowledge of greenboot, not verified in this repository.)
Fix: add `Requires=boot-complete.target` next to the After= (job fails with "dependency" when boot-complete.target failed; the
timer then retries at the next start). Do not use `Requisite=` (it fails the job at once when the check is still running at 2 min).
Test: `test_RE263_3...` fails on current code.

### RE263-4 (low) an OSError inside the walk escapes `main()`; post-copy never runs
`tgos-verity-migrate` `enable_objects` (os.listdir(top)/os.listdir(sub_fd), `os.fstat` in `enable_verity`) are not under the
`except OSError` that exists only around `os.open`. EIO on a directory read gives a traceback, exit 1, no post-copy, and the
state ("walk only") repeats each boot. The docstring/README say any failure leaves the rest to post-copy.
Fix: wrap the walk body in `try/except OSError as exc: counts["stop"] = exc.strerror`. Test `test_RE263_4...` fails on current code.

### RE263-5 (low) object is opened before it is known to be a regular file, without O_NOCTTY
`enable_verity`: `os.open(name, O_RDONLY|O_CLOEXEC|O_NOFOLLOW|O_NONBLOCK)` then `fstat`. A bare repository stores device nodes
and FIFOs as `.file` objects; ostree's `_ostree_ensure_fsverity` (ostree-repo-verity.c:222-231) does `fstatat(AT_SYMLINK_NOFOLLOW)`
and skips non-regular files without opening. Opening a tty node would make it the controlling terminal (no O_NOCTTY); other
devices have open side effects. Unlikely in OS commits, cheap to fix: `os.stat(name, dir_fd=dir_fd, follow_symlinks=False)` first
(as ostree), and add `O_NOCTTY`. Test `test_RE263_5...` fails on current code.

### RE263-6 (low, test gap) the open mode is not tested
All 38 tests pass if `enable_verity` opens with `O_RDWR` (mutant checked: only the build.sh-dependent tests failed, and only because
my copy lacked build.sh). With O_RDWR the real kernel answers ETXTBSY (own writable descriptor) for every object; the walk reads it as
"skipped" and the whole job falls back to post-copy under the lock, silently, with the success message. `test_RE263_6...` (passes
now) asserts O_RDONLY via F_GETFL in the faked ioctl. Add it to tests/test_verity_migrate.py. Related (low): `SKIP` contains
EINVAL, EFBIG, EMSGSIZE, ETXTBSY, which post-copy treats as hard errors (`_ostree_fsverity_enable` only tolerates EEXIST/ENOTTY/
EOPNOTSUPP): a systematic error is invisible in the walk (counted "skipped") and shows only as a post-copy failure under the lock.
Suggest: stop the walk (leave it to post-copy) when `skipped` exceeds a small number of non-ENOENT answers with `enabled == 0`.

### RE263-2 (low, doc) "no object is open for writing under its final name" is not what the source says
evidence/fixes/verity-unlocked/README.md ("Why the walk needs no lock"), helper docstring step 2. ostree-repo-commit.c:195-211:
`_ostree_tmpf_fsverity` runs before `glnx_link_tmpfile_at`, but it returns early when `fs_verity_wanted == NO`
(ostree-repo-verity.c:182-183), i.e. in any ostree process that read the repo config before this unit set `maybe`; then the
O_TMPFILE writable fd is still open after the link (until `glnx_tmpfile_clear`, line 211). The walk meets ETXTBSY there and skips
it (handled), but post-copy then fails on the same object if it is still open, which exits 1 until the next start. Narrow window.
Fix: reword ("normally"); optionally retry ETXTBSY objects once at the end of the walk.

### RE263-1 (low, doc) "post-copy now holds the lock only for what the walk left" / "That it is now short is UNIT"
docs/decisions.md D-115 bullet ("That it is now short is UNIT; the lab repeats ... [UNTESTED]"), DEVELOPMENT.md E-263.
Unit tests cannot show a duration; the sentence labels an untested claim as UNIT. Post-copy still holds the lock for the full
listing of ~246k loose objects plus an fstatat+openat+ioctl(EEXIST) per object (also commit/dirtree/dirmeta), at idle I/O class and
with the cache squeezed by MemoryHigh, so the metadata may come from disk. The README's "Not shown" is honest; the D-115 text should
say "expected to be shorter; [UNTESTED]". 

### RE263-7 (low, doc) MemoryHigh: "taken back from it first, not from a running game"
service lines 14-17, decisions.md, README table. memory.high only makes the kernel reclaim inside this cgroup once it exceeds the
limit; under global pressure the kernel does not prefer this cgroup. What it does give: the unit's own cache is held near 512M.
Say that. (Cgroup-v2 dirty-page throttling of the Merkle-tree pages is the only slowdown risk; not shown either way.)

## Checked, no finding
- ioctl number, struct size/offsets, values (Q1); `had`/EEXIST accounting; walk order; link handling (`objects`, fan-out dir, object).
- `mount -o remount,rw /sysroot` vs ostree's `mount("/sysroot","/sysroot",NULL,MS_REMOUNT|MS_SILENT,NULL)`: same kernel call; host unaffected while the superblock is rw.
- build.sh: timer link, `systemd-analyze verify` glob; no other file in the repo references the service as a multi-user.target want.
- Mutants that still fail the repo's tests: walk before/without the namespace, walk when the namespace is refused (test 2).

Files: tests added at /tmp/e263-review/test_review.py (3 fail on current code: RE263-3/-4/-5; RE263-6 passes and is a guard).
