"""lab/kernel-layer: the seal itself, on a process's own memory, and what the runner makes of a run. The kernel and the VM are the lab's part."""
import importlib.util
import json
import os
import re
import shutil
import signal
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
HERE = REPO / "lab/kernel-layer"
PROGRAM = r"""
import ctypes, mmap, os, socket, sys, time
m = mmap.mmap(-1, 5 * 4096); at = ctypes.addressof(ctypes.c_char.from_buffer(m)); m[4096] = m[8192] = 1
def ask(line):
    for _ in range(200):
        s = socket.socket(socket.AF_UNIX)
        try: s.connect(os.environ["SEAL_SOCKET"]); break
        except OSError: time.sleep(0.01)
    s.sendall(line.encode()); s.shutdown(socket.SHUT_WR)
    return s.makefile().read()
print("preload", os.environ.get("LD_PRELOAD"), hex(at)[2:])
print(ask(eval(sys.argv[1])).strip(), flush=True)
print("read", m[4096], m[8192], flush=True)
for page in eval(sys.argv[2]): m[page * 4096 + 5] += 7; print("wrote", page, flush=True); time.sleep(0.03)
print("log", *ask("log").splitlines(), sep="\n", flush=True); print("log", *ask("log").splitlines(), sep="\n")
"""


def load(name: str):
    spec = importlib.util.spec_from_file_location("kernel_layer_" + name, HERE / f"{name}.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


run, cost = load("run"), load("cost")


@pytest.fixture(scope="module")
def library(tmp_path_factory):
    if not shutil.which("gcc"):
        pytest.skip("no gcc")
    out = tmp_path_factory.mktemp("seal") / "seal.so"
    subprocess.run(["gcc", "-shared", "-fPIC", "-O2", "-Wall", "-Wextra", "-Werror", "-pthread", "-o", out, HERE / "seal.c"], check=True)
    return out


def ran(library, ask: str, pages: str) -> tuple[int, list[str], int]:
    """The exit code, the lines after the first, and the address of the memory."""
    env = {**os.environ, "LD_PRELOAD": str(library), "SEAL_SOCKET": str(library.with_name("socket"))}
    p = subprocess.run([sys.executable, "-c", PROGRAM, ask, pages], env=env, capture_output=True, text=True, timeout=30)
    first, *rest = p.stdout.splitlines() or [p.stderr]
    assert first.startswith("preload None "), "the programs that QEMU starts must not get the seal"
    return p.returncode, rest, int(first.split()[2], 16)


@pytest.mark.parametrize("sealed", [1, 2])
def test_sealed_pages_can_be_read_and_take_no_write_and_their_neighbours_do(library, sealed):
    code, said, _ = ran(library, 'f"seal {at + 4096:x} 2000"', f"(0, 3, {sealed})")
    assert said == ["done", "read 1 1", "wrote 0", "wrote 3"] and code == -signal.SIGSEGV


@pytest.mark.parametrize("ask", ['f"seal {at + 1:x} 1000"', 'f"seal {at:x} 10"', 'f"seal {at:x} 0"', 'f"audit {at + 1:x} 1000"', 'f"audit {at:x} 10"', '"seal"', '"open 1000 1000"', 'f"unseal {at:x} 1000"'])
def test_what_is_no_whole_page_or_no_known_word_seals_nothing(library, ask):
    code, said, _ = ran(library, ask, "(0, 1, 2)")
    assert said[0].startswith("failed") and said[2:] == ["wrote 0", "wrote 1", "wrote 2", "log", "log"] and code == 0


def test_a_seal_that_the_kernel_refuses_is_not_called_done(library):
    assert ran(library, '"seal 1000 1000"', "()")[1][0] == "failed: Cannot allocate memory"


def test_the_audit_lets_every_write_through_names_the_byte_and_forgets_what_it_told(library):
    code, said, at = ran(library, 'f"audit {at + 4096:x} 2000"', "(0, 1, 1, 2)")
    if said[0] == "failed: Operation not permitted":
        pytest.skip("userfaultfd is not for this account here")
    assert code == 0 and said[:6] == ["done", "read 1 1", "wrote 0", "wrote 1", "wrote 1", "wrote 2"]
    first, second = "\n".join(said[6:]).split("log")[1:]
    assert [x.split()[1:] for x in first.split("\n") if x] == [[f"{at + 4096:x}", "5+00>07,"], [f"{at + 4096:x}", "5+07>0e,"], [f"{at + 8192:x}", "5+00>07,"]]
    assert not second.strip()


def test_the_names_of_changed_bytes(tmp_path):
    (tmp_path / "System.map").write_text("0000000000000000 A percpu\nffffffff81000000 T _text\nffffffff81000100 t one\nffffffff81000200 T two\nffffffff81800000 D __start_rodata\nffffffff81800020 r table\n")
    table = run.symbols(tmp_path)
    guest, host = {"code": (0x5000000, 0x700000), "rodata": (0x5800000, 0x100000)}, {"code": 0x7f0000000000, "rodata": 0x7f1000000000}
    assert run.changed_by("1.5 7f0000000000 1ff+00>01,200+00>01,205+00>01,", table, guest, host) == ("code", ["one+0xff", "two+0x0", "two+0x5"])
    assert run.changed_by("1.5 7f1000000000 24+00>01,", table, guest, host) == ("rodata", ["table+0x4"])
    assert run.changed_by("1.5 7f0000001000 ", table, guest, host) == ("code", [])


def test_a_guest_that_does_not_say_where_its_kernel_lies_is_no_run():
    code, constants = "RANGE 14c00000-164ac6a7 : Kernel code\n", "RANGE 16600000-17905fff : Kernel rodata\n"
    assert run.ranges_of(code + constants) == {"code": (0x14c00000, 0x18ad000), "rodata": (0x16600000, 0x1306000)}
    for said in ("", code, constants, "RANGE 00000000-00000000 : Kernel code\nRANGE 00000000-00000000 : Kernel rodata\n"):
        with pytest.raises(RuntimeError):
            run.ranges_of(said)


REFUSED = "error: kvm run failed Bad address\nRAX=0"
BEFORE = "getppid=1 version=Linux kptr_restrict=0"


@pytest.mark.parametrize("case, mode, stopped, finished, after, guest, qemu, want", [
    ("write-code", "seal", "internal-error", False, "nothing", [], REFUSED, ("stopped by the layer", False)),
    ("write-code", "none", "internal-error", False, "nothing", [], REFUSED, ("stopped: internal-error", False)),
    ("write-code", "seal", "internal-error", False, "nothing", [], "KVM internal error. Suberror: 1", ("stopped: internal-error", False)),
    ("write-code", "seal", "shutdown", False, "nothing", [], "", ("stopped: shutdown", False)),
    ("write-code", "seal", None, False, "nothing", [], "", ("no end", False)),
    ("write-code", "seal", None, True, BEFORE, [], "", ("finished", False)),
    ("write-code", "none", None, True, "getppid=4242 version=Linux kptr_restrict=0", [], "", ("finished", True)),
    ("write-constant", "none", None, True, "getppid=1 version=Changedion kptr_restrict=0", [], "", ("finished", True)),
    ("write-setting", "none", None, True, BEFORE, [], "", ("finished", False)),
    ("new-code", "seal", None, True, BEFORE, ["layer_probe: code from a data page answers 4242"], "", ("finished", True)),
    ("kprobe", "audit", None, True, BEFORE, ["kprobe: 0"], "", ("finished", False)),
    ("kprobe", "audit", None, True, BEFORE, ["kprobe: 1"], "", ("finished", True)),
    ("nothing", "seal", None, True, BEFORE, [], "", ("finished", True)),
])
def test_what_a_run_is_called(case, mode, stopped, finished, after, guest, qemu, want):
    r = {"finished": finished, "before": BEFORE, "after": after, "guest": guest, **({"stopped": stopped} if stopped else {})}
    assert run.judge(case, mode, r, qemu) == want


def test_the_cost_is_with_the_layer_against_without_it():
    rows = [{"case": "bench", "end": "finished", "mode": m, "round": n, "bench": {"x": [0, 100 * n * (1.1 if m == "seal" else 1)]}} for n in range(1, 8) for m in ("none", "seal")]
    (work, without, with_, change, low, high), = cost.table(rows + [{"case": "bench", "end": "no end", "mode": "seal", "round": 9, "bench": {}}])
    assert (work, without, round(with_), round(change, 6), round(low, 6), round(high, 6)) == ("x", 400, 440, 10, 10, 10)


def test_the_record_says_what_its_rows_say():
    folder = REPO / "evidence/kernel-layer"
    rows = [json.loads(line) for line in (folder / "github/cost.jsonl").read_text().splitlines()]
    said = [[c.strip() for c in line.split("|")[2:6]] for line in (folder / "README.md").read_text().splitlines() if re.search(r"\| [-+][\d.]+ to [-+][\d.]+ % \|$", line)]
    assert said == [[f"{a:,.0f}", f"{b:,.0f}", f"{c:+.1f} %", f"{low:+.1f} to {high:+.1f} %"] for _, a, b, c, low, high in cost.table(rows)]
