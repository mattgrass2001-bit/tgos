"""Work on a PC that people use must not take their memory (KI-326, D-281): the limit of the lab, a VM's place in the kernel's order, and tools/capped.sh.

On 2026-12-22 a script without a limit took 27 GB on the owner's PC and froze his game, and the lab's VM stood at -900 there, so that the kernel would have ended
the owner's programs before it (E-560).
"""
import os
import subprocess
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
HOST = ROOT / "lab/host-container.sh"


def tool(folder: Path, name: str, text: str) -> None:
    folder.mkdir(exist_ok=True)
    (folder / name).write_text("#!/bin/bash\n" + text)
    (folder / name).chmod(0o755)


def memory(tmp_path, total_mib=31539, container="", **env):
    """`lab/host-container.sh memory` on a PC with that much memory, with a container that has that limit in bytes (none: no container)."""
    tool(tmp_path / "bin", "podman", f'[[ "$1" == inspect && -n "{container}" ]] && echo "{container}" || exit 125\n')
    tool(tmp_path / "bin", "awk", f"echo {total_mib}\n")
    p = subprocess.run(["bash", HOST, "memory"], capture_output=True, text=True, env={"PATH": f"{tmp_path}/bin:{os.environ['PATH']}", **env})
    return p.returncode, (p.stdout or p.stderr).strip()


def test_the_lab_has_8_gib_at_most_unless_told_otherwise(tmp_path):
    assert memory(tmp_path) == (0, "the PC 31539 MiB, the lab 8192, its VMs together 6492")
    assert memory(tmp_path, total_mib=8000) == (0, "the PC 8000 MiB, the lab 5600, its VMs together 3900")


@pytest.mark.parametrize("value,limit", [("6000", 6000), ("6000m", 6000), ("12g", 12288)])
def test_the_vms_get_no_more_than_the_lab_has(tmp_path, value, limit):                  # KI-45: the VMs' share came from 70 % of the PC whatever the limit was
    assert memory(tmp_path, LAB_MEMORY=value) == (0, f"the PC 31539 MiB, the lab {limit}, its VMs together {limit - 1700}")


def test_a_lab_that_exists_keeps_its_own_limit(tmp_path):
    assert memory(tmp_path, container=8 << 30, LAB_MEMORY="16g")[1] == "the PC 31539 MiB, the lab 8192, its VMs together 6492"


@pytest.mark.parametrize("value", ["100", "all", "31539", "-5", "40g"])
def test_a_limit_that_is_none_is_refused(tmp_path, value):
    code, said = memory(tmp_path, LAB_MEMORY=value)
    assert code == 1 and "LAB_MEMORY is a number" in said


def oom_adj(tmp_path, mark: bool) -> int:
    """vm_oom of lab/lib.sh on a stand-in for the VM's QEMU, in the lab's container or outside."""
    (tmp_path / "mark").touch() if mark else None
    name = f"memtest-{os.getpid()}-{int(mark)}"
    p = subprocess.Popen(["bash", "-c", f'exec -a "qemu -name x,process=tgos-{name}" sleep 30'])
    try:
        while b"process=tgos-" not in Path(f"/proc/{p.pid}/cmdline").read_bytes():
            time.sleep(0.01)
        subprocess.run(["bash", "-c", f'source "{ROOT}/lab/lib.sh"; vm_oom {name}'], check=True, capture_output=True,
                       env={**os.environ, "LAB_CONTAINER_MARK": str(tmp_path / "mark"), "LAB_ROOT": str(tmp_path)})
        return int(Path(f"/proc/{p.pid}/oom_score_adj").read_text())
    finally:
        p.kill(); p.wait()


def test_on_a_pc_that_people_use_the_kernel_ends_the_vm_before_their_programs(tmp_path):
    assert oom_adj(tmp_path, mark=True) == 1000


def test_on_a_machine_of_our_own_the_vm_is_not_put_first(tmp_path):
    assert oom_adj(tmp_path, mark=False) <= 0                                            # -900 where the test may lower it, else what it was


def test_no_lab_script_sets_the_order_by_itself():
    for f in (ROOT / "lab").glob("**/*.sh"):
        lines = [line for line in f.read_text().splitlines() if "oom_score_adj" in line and not line.lstrip().startswith("#")]
        assert not lines or f.name == "lib.sh", f"{f.name}: use vm_oom"


# --- tools/capped.sh

SCOPE = r'''
# a stand-in for systemd-run: takes the options, notes them, makes the scope's files with the limit that the test wants the kernel to show, and runs the command
while [[ "$1" != -- ]]; do echo "$1" >>"$NOTES"; shift; done; shift
own=$(sed -n "s/^0:://p" /proc/self/cgroup); mkdir -p "$CAPPED_CGROUP$own"; echo "$SHOWN" >"$CAPPED_CGROUP$own/memory.max"; echo "${SWAP:-0}" >"$CAPPED_CGROUP$own/memory.swap.max"
exec "$@"
'''


def capped(tmp_path, *args, shown="1073741824", game=False, **env):
    tool(tmp_path / "bin", "systemd-run", SCOPE)
    if game:
        (tmp_path / "cg/user.slice/user@1000.service/app.slice/app-steam-app236390-21881.scope").mkdir(parents=True)
    (tmp_path / "cg/user.slice").mkdir(parents=True, exist_ok=True)
    return subprocess.run([ROOT / "tools/capped.sh", *map(str, args)], capture_output=True, text=True,
                          env={"PATH": f"{tmp_path}/bin:{os.environ['PATH']}", "CAPPED_CGROUP": str(tmp_path / "cg"), "NOTES": str(tmp_path / "notes"), "SHOWN": shown, **env})


def test_the_command_runs_with_its_words_and_its_exit_code(tmp_path):
    p = capped(tmp_path, "bash", "-c", 'printf "<%s>" "$@"; exit 7', "x", "two words", "$HOME", "")
    assert (p.returncode, p.stdout) == (7, "<two words><$HOME><>")
    notes = (tmp_path / "notes").read_text().split()
    assert "MemoryMax=1024M" in notes and "MemorySwapMax=0" in notes and "--scope" in notes


@pytest.mark.parametrize("env", [{"shown": "max"}, {"shown": "2147483648"}, {"SWAP": "max"}])
def test_without_the_kernels_word_for_the_limit_nothing_starts(tmp_path, env):
    p = capped(tmp_path, "touch", tmp_path / "ran", **env)
    assert p.returncode == 125 and not (tmp_path / "ran").exists()


@pytest.mark.parametrize("mib", [199, 4097, 99999])
def test_no_bigger_and_no_smaller_limits(tmp_path, mib):
    assert capped(tmp_path, mib, "true").returncode == 125 and not (tmp_path / "notes").exists()


def test_while_a_game_runs_only_a_small_command_starts(tmp_path):
    p = capped(tmp_path, 2048, "true", shown=str(2048 << 20), game=True)
    assert p.returncode == 125 and "a game runs" in p.stderr
    assert capped(tmp_path, "true").returncode == 0


def test_a_bigger_command_starts_without_a_game(tmp_path):
    assert capped(tmp_path, 2048, "true", shown=str(2048 << 20)).returncode == 0
