"""Planted faults for E-371 (the kernel's config file is compared with the config the kernel carries inside): copy src/,
tools/, tests/, data/ and image/ to a temp dir (evidence/, lab/ and release/ linked), apply one fault, run the tests of
this change there. A fault is caught when the run fails (or hangs past the time limit).
Usage: python3 planted_faults.py REPO [PREFIX...]   (the Python that runs it runs the tests: with or without a zstd module)"""
import os, shutil, subprocess, sys, tempfile
from pathlib import Path

REPO = Path(sys.argv[1]).resolve()
BF = "src/tgos/policy/bootfiles.py"
TL = "tools/bootfiles.py"
TESTS = ["tests/test_kernel_embedded_config.py", "tests/test_kernel_config_gate.py", "tests/test_boot_files.py",
         "tests/test_kernel_build_facts.py", "tests/test_bootfiles_own_layers.py"]
FAULTS = [
    ("gate compares nothing", [(BF, "    return problems + kernel_config_match_problems(vmlinuz, data)", "    return problems")]),
    ("gate passes no kernel", [(BF, 'kernel_config_file_problems(kdir / "config", (kdir / "vmlinuz").read_bytes())]',
                                'kernel_config_file_problems(kdir / "config")]')]),
    ("any config matches", [(BF, "    if inside == config:\n        return []", "    if True:\n        return []")]),
    ("line ends ignored", [(BF, "    if inside == config:\n        return []",
                            '    if inside.replace(b"\\r\\n", b"\\n") == config.replace(b"\\r\\n", b"\\n"):\n        return []')]),
    ("unreadable kernel passes", [(BF, "    except ValueError as exc:\n        return [str(exc)]", "    except ValueError as exc:\n        return []")]),
    ("IKCONFIG not required", [(BF, '    "CONFIG_IKCONFIG": ("y", "the kernel carries its config inside, so the file is shown to be this kernel\'s (E-371)"),\n', "")]),
    ("two IKCFG_ST taken", [(BF, "    if st != 1 or ed != 1 or", "    if st < 1 or ed < 1 or")]),
    ("marker order not checked", [(BF, " or image.index(_IKCFG[1]) < image.index(_IKCFG[0]):", ":")]),
    ("config inside not gzip taken", [(BF, '    if not blob.startswith(b"\\x1f\\x8b"):', "    if False:")]),
    ("size limit not checked", [(BF, "    if len(out) > limit:\n        raise ValueError(f\"its {kind} stream is larger", "    if False:\n        raise ValueError(f\"its {kind} stream is larger")]),
    ("unbounded decompression", [(BF, "        out = d.decompress(data, limit + 1)", "        out = d.decompress(data)")]),
    ("cut stream taken", [(BF, "    if not d.eof:", "    if False:")]),
    ("zstd program: all frames read", [(BF, "        size = _zstd_frame_size(data)\n        return _zstd_program(data[:size], limit), data[size:]",
                                         "        return _zstd_program(data, limit), b\"\"")]),
    ("zstd frame: checksum not counted", [(BF, "    pos += 4 * ((fhd >> 2) & 1)", "    pos += 0")]),
    ("zstd frame: RLE block size taken as raw", [(BF, "        pos += 3 + (1 if (block >> 1) & 3 == 1 else block >> 3)", "        pos += 3 + (block >> 3)")]),
    ("zstd program: whole output read", [(BF, "                    while len(out) <= limit and (piece := proc.stdout.read(min(1 << 20, limit + 1 - len(out)))):\n                        out += piece",
                                           "                    out += proc.stdout.read()")]),
    ("zstd program: size limit not checked", [(BF, "    if len(out) > limit:\n        raise ValueError(f\"its zstd stream is larger", "    if False:\n        raise ValueError(f\"its zstd stream is larger")]),
    ("zstd program: failure taken", [(BF, "    if code != 0:\n        raise ValueError(\"its zstd stream is damaged", "    if False:\n        raise ValueError(\"its zstd stream is damaged")]),
    ("zstd program: no time limit", [(BF, "                timer.start()\n", "")]),
    ("zstd program: system error escapes", [(BF, "    except OSError as exc:\n        raise ValueError(f\"the zstd program could not be run", "    except KeyError as exc:\n        raise ValueError(f\"the zstd program could not be run")]),
    ("data after the payload's stream taken", [(BF, "    if rest:\n        raise ValueError(f\"the compressed kernel holds", "    if False:\n        raise ValueError(f\"the compressed kernel holds")]),
    ("appended size not compared", [(BF, "    if len(image) != size:", "    if False:")]),
    ("size not cut off xz/zstd", [(BF, "_inflate(payload if kind == \"gzip\" else payload[:-4], kind, VMLINUX_LIMIT)", "_inflate(payload, kind, VMLINUX_LIMIT)")]),
    ("second gzip member in the config taken", [(BF, "    if rest:\n        raise ValueError(f\"the config inside the kernel has", "    if False:\n        raise ValueError(f\"the config inside the kernel has")]),
    ("xz without memory limit", [(BF, "lzma.LZMADecompressor(lzma.FORMAT_XZ, XZ_MEMLIMIT)", "lzma.LZMADecompressor(lzma.FORMAT_XZ)")]),
    ("duplicate line reported as reordering", [(BF, "    extra, missing = Counter(mine) - Counter(theirs), Counter(theirs) - Counter(mine)",
                                                "    extra, missing = Counter(set(mine) - set(theirs)), Counter(set(theirs) - set(mine))")]),
    ("old boot protocol taken", [(BF, '    if struct.unpack_from("<H", vmlinuz, 0x206)[0] < 0x208:', '    if struct.unpack_from("<H", vmlinuz, 0x206)[0] < 0x200:')]),
    ("payload past the end taken", [(BF, "    if length < 8 or start + length > len(vmlinuz):", "    if length < 8 or start > len(vmlinuz):")]),
    ("too short a payload taken", [(BF, "    if length < 8 or start + length > len(vmlinuz):", "    if not length or start + length > len(vmlinuz):")]),
    ("payload offset ignored", [(BF, '    start = ((vmlinuz[0x1f1] or 4) + 1) * 512 + struct.unpack_from("<I", vmlinuz, 0x248)[0]',
                                 "    start = ((vmlinuz[0x1f1] or 4) + 1) * 512")]),
    ("setup sectors 0 not read as 4", [(BF, "    start = ((vmlinuz[0x1f1] or 4) + 1) * 512", "    start = (vmlinuz[0x1f1] + 1) * 512")]),
    ("no setup header taken", [(BF, '    if len(vmlinuz) < 0x250 or vmlinuz[0x202:0x206] != b"HdrS":', "    if len(vmlinuz) < 0x250:")]),
    ("tool: registry compares nothing", [(TL, '        if vmlinuz and "raw" in config_found:', "        if False:")]),
    ("tool: root compares nothing", [(TL, '(kdir / "config", (kdir / "vmlinuz").read_bytes())', '(kdir / "config")')]),
]
FAULTS.insert(0, ("control: no fault (must pass)", [(BF, "VMLINUX_LIMIT = 512 << 20", "VMLINUX_LIMIT = 512 << 20")]))
ONLY = sys.argv[2:]
FAULTS = [f for f in FAULTS if not ONLY or any(f[0].startswith(o) for o in ONLY)]
caught = planted = 0
for name, edits in FAULTS:
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        for d in ("src", "tools", "tests", "data", "image"):
            shutil.copytree(REPO / d, t / d, symlinks=True)
        for d in ("evidence", "lab", "release"):
            os.symlink(REPO / d, t / d)
        stale = False
        for rel, old, new in edits:
            f = t / rel
            text = f.read_text()
            if text.count(old) != 1:
                print(f"STALE  {name}: pattern found {text.count(old)} times in {rel}", flush=True); stale = True; break
            f.write_text(text.replace(old, new))
        if stale:
            continue
        env = dict(os.environ, PYTHONPATH=str(t / "src"), PYTHONDONTWRITEBYTECODE="1")
        try:
            r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", *TESTS,
                                "--deselect", "tests/test_boot_files.py::test_the_verifier_reads_its_own_list"],
                               cwd=t, env=env, capture_output=True, text=True, timeout=600)
            ok, out = r.returncode != 0, r.stdout
        except subprocess.TimeoutExpired:
            ok, out = True, "FAILED (hung past 600 s)"
        last = [l for l in out.splitlines() if l.startswith("FAILED")][:1]
        if name.startswith("control"):
            print(("CONTROL FAILED " if ok else "CONTROL PASSED ") + name + (f"  ({last[0][:110]})" if last else ""),
                  flush=True)
            continue
        planted += 1
        caught += ok
        print(("CAUGHT " if ok else "MISSED ") + name + (f"  ({last[0][:130]})" if last else ""), flush=True)
print(f"{caught}/{planted} planted faults caught")
