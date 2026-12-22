# E-371: a kernel's config file is taken only when it is the config the kernel carries inside (D-132)

**Level: UNIT.** Seen in a cloud container (Python 3.13, `zstd` 1.5) on `dev` at `e0a8398`. Both published 0.1.8 images
were read from the registry with `tools/bootfiles.py`'s own reader. No image build has run the new gate yet: the pull
request's two image builds are its first run.

## Why

The image build (`check_image_root`, build step 8b) and `tools/bootfiles.py` judge a kernel by its config file,
`usr/lib/modules/<version>/config` (D-125, E-254; D-126, E-255). K-10's D-125 rule and the checks that D-126 gates rest on
the options that file names. Nothing tied the file to `vmlinuz`: it is the kernel package's word about its kernel
(E-254's review, RG-3 in [../ki150/README.md](../ki150/README.md)). TGOS's kernels are built with `CONFIG_IKCONFIG=y`,
which puts the build's config, gzip-compressed, between the markers `IKCFG_ST` and `IKCFG_ED` inside the kernel.

## Change

- `src/tgos/policy/bootfiles.py`:
  - `embedded_kernel_config(vmlinuz)` reads the config out of an x86 kernel.
    - The bzImage setup header names the compressed kernel: "HdrS" at 0x202, boot protocol 2.08 or later, `setup_sects` at 0x1f1 (0 means 4), and `payload_offset` and `payload_length` at 0x248.
    - That payload must be one gzip, xz or zstd stream. For zstd this is the first frame, because the kernel's decompressor reads only that one.
    - The stream must be followed by nothing (gzip, whose last 4 bytes are the size) or by the 4-byte size the build appends (xz, zstd). It must unpack to that size.
    - The config blob between the markers, each found exactly once, must be one gzip stream.
    - Every read is bounded: 512 MiB for the kernel, 4 MiB for the config, 256 MiB of xz memory, and 120 s for the `zstd` program.
    - Anything else is a `ValueError` with the reason.
  - zstd is read with Python's `compression.zstd` (3.14), or `backports.zstd`, or else the `zstd` program. The program gets the first frame alone, and its output is read in pieces up to the limit.
  - `kernel_config_match_problems(vmlinuz, config)` gives `[]` only when the bytes are equal. Otherwise it names the lines that only the file has, and those that only the kernel's config has.
  - `kernel_config_file_problems(path, vmlinuz)` adds this comparison, and `vmlinuz` is now required.
  - `CONFIG_IKCONFIG=y` joins `KERNEL_CONFIG_REQUIRED`.
- `tools/bootfiles.py`: `read`/`add --root` compare. So does `--registry`, with the kernel that the image ends up with, since a TGOS layer may replace it.
- Tests:
  - `tests/kernel_image.py` builds a kernel with the real layout: a PE/COFF image that is also a bzImage, with a gzip, xz or zstd payload holding a stand-in vmlinux with the config inside.
  - `tests/test_kernel_embedded_config.py` is new.
  - The fixtures of `tests/test_boot_files.py`, `tests/test_kernel_config_gate.py`, `tests/test_kernel_build_facts.py` and `tests/test_bootfiles_own_layers.py` now carry kernels whose config is inside.
  - The gate's fixture of 0.1.8's config lines gains `CONFIG_IKCONFIG=y`.

## Results

| What | Result | File |
|---|---|---|
| Both published 0.1.8 images (`tgos@sha256:f02beaea...`, `tgos-nvidia@sha256:c0022207...`), read from the registry by `registry_boot_files()` | Their kernel 7.3.6-ogc4.1 (vmlinuz 19,680,272 bytes) carries 303,749 bytes of config, SHA-256 `c81f25ce...`, the file byte for byte: no problem. With one line of the file changed, that line is named. About 1 s per image for both readings | [real-kernel.txt](real-kernel.txt) (the `zstd` program), [real-kernel-zstd-module.txt](real-kernel-zstd-module.txt) (`backports.zstd`) |
| The tests on the old code (`dev` at `e0a8398`) | 47 fail, among them the gate, the tool and the registry tests, and `CONFIG_IKCONFIG` not being required | [old-code-new-tests.txt](old-code-new-tests.txt) |
| Planted faults, with the `zstd` program and with Python's zstd module | 34 of 34 caught on each path; the control passes | [planted-faults.txt](planted-faults.txt), [planted-faults-zstd-module.txt](planted-faults-zstd-module.txt) |
| The whole suite | See the file | [suite.txt](suite.txt) |

The tool for the registry check is [tools/real_kernel.py](tools/real_kernel.py), and the one for the faults is
[tools/planted_faults.py](tools/planted_faults.py).

## Review

An independent review (Sonnet; [review/REPORT.md](review/REPORT.md), probes in
[review/test_review371.py](review/test_review371.py)) found no HIGH. Its points:

| Id | Severity | Point | Done |
|---|---|---|---|
| RE371-1 | medium | The records still called the comparison a later step | D-126's alternative 3 points to D-132; E-371 row; status, KI-150, threat model, build-and-test, image README |
| RE371-2 | low | The `zstd` program read every frame, the module and the kernel only the first | The program gets the first frame alone (`_zstd_frame_size`); anything after the stream but the size is refused on both paths, and the size must match |
| RE371-3 | low | A second gzip member in the config blob was ignored | Refused (`/proc/config.gz` would show it) |
| RE371-4 | low | An `OSError` from the `zstd` program escaped, and its time limit started only after its output ended | Named problems; a timer stops the program after 120 s |
| RE371-5 | low | Two tests failed without the `zstd` program; the "neither" branch could not run | Skips where the program is missing (CI installs it), and a test of its own for "neither" |
| RE371-6 | low | `kernel_config_file_problems` compared nothing without `vmlinuz` | `vmlinuz` is required |
| RE371-7 | low | "the options judged are the kernel's own" said more than the code; a doubled line was reported as reordering | The wording says what is read and what is not caught; lines are counted |
| RE371-8 | low | xz was decoded without a memory limit | 256 MiB |

All six probes that failed on the reviewed code pass now.

## Not shown

- An image build running the gate: the pull request's two image builds are the first. They need Python's zstd module
  (expected in Fedora's Python 3.14, as E-268 uses it) or the `zstd` program.
- A kernel with an xz or gzip payload, or with `setup_sects` 0, on real data. Only the test kernels have them; TGOS's
  kernels are zstd.
- A `vmlinuz` crafted to name another payload in its setup header than the one its boot code runs. That is not caught
  here (D-132's consequences); the kernel's digest in `boot-files.json` pins the file.
