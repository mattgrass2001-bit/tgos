"""lab/kernel-layer: the seal itself, on a process's own memory, and how a changed byte gets its function's name. The kernel and the VM are the lab's part."""
import importlib.util
import os
import shutil
import signal
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parents[1] / "lab/kernel-layer"
PROGRAM = r"""
import ctypes, mmap, os, socket, sys, time
m = mmap.mmap(-1, 3 * 4096); at = ctypes.addressof(ctypes.c_char.from_buffer(m)); m[4096] = 1
def ask(line):
    for _ in range(200):
        s = socket.socket(socket.AF_UNIX)
        try: s.connect(os.environ["SEAL_SOCKET"]); break
        except OSError: time.sleep(0.01)
    s.sendall(line.encode()); s.shutdown(socket.SHUT_WR)
    return s.makefile().read()
print(ask(eval(sys.argv[1])).strip(), flush=True)
for page in eval(sys.argv[2]): m[page * 4096 + 5] = 7; print("wrote", page, flush=True)
time.sleep(0.05); print(ask("log"), end="", flush=True); print(hex(at + 4096))
"""


@pytest.fixture(scope="module")
def library(tmp_path_factory):
    if not shutil.which("gcc"):
        pytest.skip("no gcc")
    out = tmp_path_factory.mktemp("seal") / "seal.so"
    subprocess.run(["gcc", "-shared", "-fPIC", "-O2", "-Wall", "-Wextra", "-Werror", "-pthread", "-o", out, HERE / "seal.c"], check=True)
    return out


def ran(library, ask: str, pages: str) -> subprocess.CompletedProcess:
    env = {**os.environ, "LD_PRELOAD": str(library), "SEAL_SOCKET": str(library.with_name("socket"))}
    return subprocess.run([sys.executable, "-c", PROGRAM, ask, pages], env=env, capture_output=True, text=True, timeout=30)


def test_a_sealed_page_takes_no_write_and_its_neighbours_do(library):
    p = ran(library, 'f"seal {at + 4096:x} 1000"', "(0, 2, 1)")
    assert p.stdout.splitlines()[:3] == ["done", "wrote 0", "wrote 2"] and "wrote 1" not in p.stdout
    assert p.returncode == -signal.SIGSEGV


@pytest.mark.parametrize("ask", ['f"seal {at + 1:x} 1000"', 'f"seal {at:x} 10"', 'f"seal {at:x} 0"', '"seal"', '"open 1000 1000"', 'f"unseal {at:x} 1000"'])
def test_what_is_no_whole_page_or_no_known_word_seals_nothing(library, ask):
    p = ran(library, ask, "(0, 1, 2)")
    assert p.stdout.startswith("failed") and p.stdout.count("wrote") == 3 and p.returncode == 0, p.stderr


def test_the_audit_lets_the_write_through_and_names_the_byte(library):
    p = ran(library, 'f"audit {at + 4096:x} 1000"', "(0, 1, 2)")
    if p.stdout.startswith("failed: Operation not permitted"):
        pytest.skip("userfaultfd is not for this account here")
    done, *wrote, line, at = p.stdout.splitlines()
    assert (done, wrote) == ("done", ["wrote 0", "wrote 1", "wrote 2"])
    assert line.split()[1:] == [at[2:], "5+00>07,"]


def test_the_name_of_a_changed_byte(tmp_path):
    spec = importlib.util.spec_from_file_location("kernel_layer_run", HERE / "run.py")
    run = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(run)
    (tmp_path / "System.map").write_text("0000000000000000 A percpu\nffffffff81000000 T _text\nffffffff81000100 t one\nffffffff81000200 T two\nffffffff82000000 D data\n")
    table = run.symbols(tmp_path)
    assert [run.name_of(table, x) for x in (0, 0x1ff, 0x200, 0x1000010)] == ["_text+0x0", "one+0xff", "two+0x0", "data+0x10"]
