# Review of E-371 (wip/kernel-embedded-config, HEAD 649be34)

**Verdict: no HIGH.** The boot-protocol parsing is right for the kernels TGOS builds on, and the gate and both tool paths do compare.
One MEDIUM (records not updated) and seven LOW. None of the LOW ones is reachable with a kernel built by the normal kernel build.

## What was run
- The four test files: 175 passed, 1 skipped (python3 3.13). `test_kernel_embedded_config.py` with a venv that has backports.zstd: 34 passed.
- `evidence/.../tools/planted_faults.py`: control passed, 24/24 caught, as claimed (with python3, no zstd module).
- Probes: [test_review371.py](test_review371.py) (`PYTHONPATH=src python3 -m pytest -q evidence/fixes/kernel-embedded-config/review/test_review371.py`): 6 fail with python3 (with backports.zstd, 5: the module path refuses the second frame).
- Not re-run: the real-kernel registry reading (I read its committed output only), and no image build.

## Checked and found right
- Offsets 0x1f1 (0 means 4), 0x202, 0x206 >= 0x208, 0x248/0x24c relative to the protected-mode code; the `len >= 0x250` guard covers every unpack.
- The kernel's appended 4-byte size (inside payload_length) is skipped on the module and program paths; gzip needs none.
- One-frame reading on the module path matches `lib/decompress_unzstd.c`, which decompresses the first frame only (from memory, not re-read).
- lz4/lzo/bzip2/lzma, `CONFIG_IKCONFIG=m` or off, a missing or repeated marker: all named, none passes.
- A marker string in the config cannot confuse the search: the blob is compressed (a chance 8-byte hit would fail closed).
- Output is bounded for gzip, xz, zstd (module and program), and the inner config. Registry path: it now keeps vmlinuz bytes (~20 MB per kernel;
  the file was already read whole before), and compares the final vmlinuz after a TGOS layer replaces one.

## Findings

### RE371-1 MEDIUM: records still say the comparison is not done
- `docs/decisions.md:4042` (and context): "comparing ... stays a later step (E-254's RG-3)". `grep E-371 DEVELOPMENT.md docs/*.md` finds no row.
- CLAUDE.md asks for a section 4 row and a search for old wording. Expected for a WIP commit, but it blocks the merge.
- Fix: add the E-371 row, amend the decision (or add one), and check the D-125/D-126 text. Say that no image build has run the new gate (if so).

### RE371-2 LOW: the zstd program path reads every frame; the module path and the kernel read one
- `_zstd_program`, `bootfiles.py:632`. `zstd -dc` concatenates frames. Probe `test_re1[program]`: first frame has no config, second frame has it:
  the comparison returns [] (pass). With backports.zstd the same image is refused. So the two paths disagree, and one passes a file that is not the booted kernel's.
- Needs a crafted vmlinuz, but `tools/bootfiles.py` on a 3.13 machine without the module takes this path.
- Fix: walk the frame's block headers to find its end and pass only that to the program. Simpler: require the output length to equal the appended
  size (`struct.unpack("<I", data[-4:])`) for zstd and xz, on both paths, or require the module and drop the fallback.

### RE371-3 LOW: a second gzip member (or junk) in the config blob is ignored
- `_inflate` returns after the first stream (`d.unused_data` unchecked). Probe `test_re2`: `gzip(config)+gzip(b"CONFIG_CMDLINE_BOOL=y\n")` passes, while
  `zcat /proc/config.gz` would show both. "Byte for byte" then holds only for the first member.
- Fix: for the blob, refuse when `d.unused_data` is not empty (the real kernel's blob ends exactly at IKCFG_ED; confirm with real_kernel.py).

### RE371-4 LOW: OSError from the zstd fallback escapes instead of becoming a named problem
- `bootfiles.py:613-624` (TemporaryDirectory, write_bytes, Popen); `embedded_kernel_config` and `kernel_config_match_problems` catch only ValueError.
  Probe `test_re3` (ENOSPC, EACCES): traceback. It fails closed, so no silent pass.
- Fix: `except OSError as exc: raise ValueError(f"the zstd program could not be run ({exc})")`, plus a test.
- Related: the 120 s limit (`:628`) starts only after stdout reaches EOF, so a hung zstd blocks in `read()` for ever. Use a `threading.Timer(120, proc.kill)`
  or `communicate`-style timeout, or drop the "did not finish" claim. No test covers that branch.

### RE371-5 LOW: two tests fail without the zstd program, and the "neither ... nor" branch is dead
- `tests/test_kernel_embedded_config.py:48` calls `bzimage(CONFIG, "zstd")` before `if shutil.which("zstd")`; `compress()` asserts the program.
  With an empty PATH: 2 failed (this one and `[zstd]` of the payload-kinds test), so the `else` at :54 can never run.
- Fix: skip `[zstd]` when there is no program; in the other test build the image with `payload=b"\x28\xb5\x2f\xfd" + bytes(64)` for the else case.

### RE371-6 LOW: `kernel_config_file_problems(path)` still passes without comparing
- `bootfiles.py:731`: `vmlinuz: bytes | None = None`. Both callers pass it, but a future caller that forgets gets the old trust silently.
- Fix: make the argument required.

### RE371-7 LOW: wording that is a little stronger than the code
- `bootfiles.py:501-503` "the options judged are the kernel's own": what is read is the payload that the setup header *names*. The EFI stub and the
  decompressor use link-time symbols, not payload_offset/length, so this holds for an honestly built vmlinuz, not a crafted one. Say "the config in the
  compressed kernel that vmlinuz's setup header names". This guards against a package whose file and kernel differ, not a hostile vmlinuz.
- `bootfiles.py:720-722`: "the same lines in another order or with other line ends" is also printed when only the *count* of a line differs.
  Seen: the file with its first line appended again gets this message (probe `test_re5`). Fix: compare `collections.Counter`s, or say "the bytes differ".

### RE371-8 LOW: xz is decoded without a memory limit
- `bootfiles.py:645` `lzma.LZMADecompressor(lzma.FORMAT_XZ)`. Probe `test_re4`: a stream declaring a 1.5 GiB dictionary is accepted. The pages are mostly
  untouched and a MemoryError would be caught (`:652`), so the effect is small. zstd is capped by its default window limit.
- Fix: `memlimit=256 << 20` (a kernel's xz dictionary is at most some tens of MiB).

## Test gaps (besides the probes)
No test for: several frames, trailing data in the blob, OSError or timeout in the program path, and a registry kernel where a TGOS layer replaces
vmlinuz but not config (this must be refused; the code does, nothing pins it).
