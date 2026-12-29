"""Work on a PC that people use must not take their memory (KI-326, D-281): the limit of the lab, a VM's place in the kernel's order, and tools/capped.sh.

On 2026-12-22 a script without a limit took 27 GB on the development PC and froze a game, and the lab's VM stood at -900 there, so that the kernel would have ended the person's
programs before it (E-560). podman, systemd and QEMU are stand-ins here that write down what they are asked for.
"""
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
HOST = ROOT / "lab/host-container.sh"
ID = "ab12" * 16
GAME = "user.slice/user-1000.slice/user@1000.service/app.slice/app-steam-app236390-21881.scope"


def tool(tmp_path, name: str, text: str) -> None:
    (tmp_path / "bin").mkdir(exist_ok=True)
    (tmp_path / "bin" / name).write_text("#!/bin/bash\n" + text)
    (tmp_path / "bin" / name).chmod(0o755)


def pc(tmp_path, game=False, wine=False, lab=None) -> dict:
    """The environment of a script on a made-up PC. lab: what the kernel shows as the limit of the lab's running container."""
    groups = tmp_path / "cg"
    (groups / "user.slice").mkdir(parents=True, exist_ok=True)
    if game:
        (groups / GAME).mkdir(parents=True)
    conmon = ""
    if lab:
        (groups / f"machine.slice/libpod-{ID}.scope").mkdir(parents=True)
        (groups / f"machine.slice/libpod-{ID}.scope/memory.max").write_text(f"{lab}\n")
        conmon = f"echo '4711 /usr/bin/conmon --api-version 1 -c {ID} -u {ID} -r /usr/bin/crun -n tgos-lab --exit-dir /run/x'"
    other = "echo '4712 /usr/bin/conmon --api-version 1 -c " + "cd34" * 16 + " -r /usr/bin/crun -n tgos-lab-2 --exit-dir /run/x'"
    tool(tmp_path, "pgrep", f'case "${{!#}}" in conmon) {other}; {conmon or ":"} ;; wineserver) {"echo 99 wineserver" if wine else "exit 1"} ;; *) exec /usr/bin/pgrep "$@" ;; esac\n')
    return {"PATH": f"{tmp_path}/bin:{os.environ['PATH']}", "PC_CGROUP": str(groups), "NOTES": str(tmp_path / "notes")}


# --- lab/host-container.sh

def lab(tmp_path, *words, total_mib=31539, container="", env=None, **more):
    """`lab/host-container.sh WORDS` on a PC with that much memory, with a container that has that limit in bytes (none: no container)."""
    tool(tmp_path, "podman", f'echo "$*" >>"$NOTES"; case "$1 $2" in "inspect "*) [[ -n "{container}" ]] && echo "{container}" || exit 125 ;; "container exists") exit 1 ;; "exec "*) echo running ;; esac\n')
    tool(tmp_path, "awk", f"echo {total_mib}\n")
    tool(tmp_path, "findmnt", "echo ext4\n"); tool(tmp_path, "df", "echo 500G\n")
    (tmp_path / "notes").write_text("")
    p = subprocess.run(["bash", HOST, *map(str, words)], capture_output=True, text=True, env={**(env or pc(tmp_path)), "LAB_TRY_WITHOUT_ROOT": "1", **more})
    return p, [line for line in (tmp_path / "notes").read_text().splitlines() if not line.startswith(("inspect", "image exists", "container exists"))]


def memory(tmp_path, **more):
    p, _ = lab(tmp_path, "memory", **more)
    return p.returncode, (p.stdout or p.stderr).strip()


def test_the_lab_and_the_commands_beside_it_have_8_gib_together(tmp_path):
    assert memory(tmp_path) == (0, "the PC 31539 MiB, the lab 7168, its VMs together 6144")
    assert memory(tmp_path, total_mib=8000) == (0, "the PC 8000 MiB, the lab 5600, its VMs together 4576")


@pytest.mark.parametrize("value,limit", [("6000", 6000), ("6000m", 6000), ("12g", 12288)])
def test_the_vms_get_no_more_than_the_lab_has(tmp_path, value, limit):                  # KI-45: the VMs' share came from 70 % of the PC whatever the limit was
    assert memory(tmp_path, LAB_MEMORY=value) == (0, f"the PC 31539 MiB, the lab {limit}, its VMs together {limit - 1024}")


def test_a_lab_that_exists_keeps_its_own_limit_and_says_so_when_it_is_larger(tmp_path):
    p, _ = lab(tmp_path, "memory", container=22077 << 20)
    assert "the lab 22077, its VMs together 21053" in p.stdout and "may use 22077 MiB, not 7168" in p.stderr
    p, _ = lab(tmp_path, "memory", container=4096 << 20)
    assert "the lab 4096" in p.stdout and not p.stderr
    p, _ = lab(tmp_path, "memory", env=pc(tmp_path, lab=9000 << 20))                      # without root podman does not see the container; its control group shows the limit
    assert "the lab 9000" in p.stdout


@pytest.mark.parametrize("value", ["100", "all", "31539", "-5", "40g"])
def test_a_limit_that_is_none_is_refused(tmp_path, value):
    code, said = memory(tmp_path, LAB_MEMORY=value)
    assert code == 1 and "LAB_MEMORY is a number" in said


def test_the_container_starts_with_its_limits(tmp_path):
    p, asked = lab(tmp_path, "start", tmp_path)
    assert p.returncode == 0, p.stderr
    words = asked[0].split()
    assert words[0] == "run" and "--oom-score-adj=1000" in words
    assert [words[words.index(option) + 1] for option in ("--memory", "--memory-swap")] == ["7168m", "7168m"]      # equal: no swap
    assert f"LAB_MEM_RESERVE_MB={31539 - 6144}" in words
    assert "12288m" in lab(tmp_path, "start", tmp_path, LAB_MEMORY="12g")[1][0].split()      # somebody's own larger PC
    _, asked = lab(tmp_path, "build")
    assert asked[0].startswith("build --memory 4g --memory-swap 4g ")


@pytest.mark.parametrize("kind", ["game", "wine"])
def test_the_lab_waits_while_a_game_runs(tmp_path, kind):
    env = pc(tmp_path, **{kind: True})
    for words in (["build"], ["start", tmp_path], ["again"], ["run", "lab/vm-start.sh", "tgos-dev"], ["run", "bash", "-c", "lab/vm-stop.sh x; lab/vm-start.sh x"], ["run", "lab/image-build.sh", "lab/vm-ssh.sh "]):
        p, asked = lab(tmp_path, *words, env=env)
        assert p.returncode == 1 and "a game runs" in p.stderr and not asked, words
        assert lab(tmp_path, *words, env=env, LAB_DURING_GAME="1")[0].returncode == 0
    for words in (["run", "bash"], ["run", "lab/vm-stop.sh", "tgos-dev"], ["run", "bash", "lab/vm-stop.sh", "tgos-dev"], ["run", "lab/vm-ssh.sh", "tgos-dev"], ["stop"], ["status"]):
        p, asked = lab(tmp_path, *words, env=env)
        assert p.returncode == 0 and asked, words


def test_without_a_game_the_lab_runs(tmp_path):
    for words in (["build"], ["start", tmp_path], ["again"], ["run", "lab/vm-start.sh", "tgos-dev"]):
        assert lab(tmp_path, *words)[0].returncode == 0, words
    _, asked = lab(tmp_path, "run", "lab/vm-start.sh", "tgos-dev", LAB_KEEP_FREE_MB="4000")
    assert "LAB_KEEP_FREE_MB=4000" in asked[-1].split()


# --- lab/vm-start.sh and lab/lib.sh

def start_vm(tmp_path, available: int, pc_total=31539, mem=6144, mark=True, **more):
    """lab/vm-start.sh with a stand-in for QEMU. Returns the process, and the VM's size (None: it did not start)."""
    vm = tmp_path / "lab/vms/tgos-x"
    vm.mkdir(parents=True, exist_ok=True); (tmp_path / "ovmf").mkdir(exist_ok=True)
    for f in ("OVMF_CODE.secboot.fd", "OVMF_VARS.secboot.fd", "OVMF_VARS.fd"):
        (tmp_path / "ovmf" / f).touch()
    (vm / "vm.conf").write_text(f"NAME=tgos-x\nMEM={mem}\nCPUS=1\nSSH_PORT=1\nVM_USER=x\nVARS_EXT=fd\n"); (vm / "vars-sb.fd").touch(); (vm / "disk.qcow2").touch()
    (vm / "logs").mkdir(exist_ok=True); (vm / "logs/boots.log").write_text("")
    if mark:
        (tmp_path / "mark").touch()
    tool(tmp_path, "awk", f'case "$1" in *MemTotal*4096*) echo {pc_total // 4} ;; *MemTotal*) echo {pc_total} ;; *MemAvailable*) echo {available} ;; *) exec /usr/bin/awk "$@" ;; esac\n')
    tool(tmp_path, "swtpm", ""); tool(tmp_path, "socat", "")
    tool(tmp_path, "qemu-system-x86_64", 'echo "$*" >"$LAB_ROOT/asked"; while [[ $1 != -m ]]; do shift; done; echo "$2" >>"$NOTES"\n'
         '( exec -a "qemu,process=tgos-tgos-x" sleep 20 </dev/null >/dev/null 2>&1 ) & echo $! >"$LAB_ROOT/vms/tgos-x/run/qemu.pid"; sleep 0.2\n')
    (tmp_path / "notes").unlink(missing_ok=True)
    env = {**pc(tmp_path), "LAB_ROOT": str(tmp_path / "lab"), "OVMF_DIR": str(tmp_path / "ovmf"), "LAB_CONTAINER_MARK": str(tmp_path / "mark"), "LAB_VM_WAIT": "0", **more}
    p = subprocess.run(["bash", ROOT / "lab/vm-start.sh", "tgos-x", "--tpm", "off"], capture_output=True, text=True, env=env)
    pid = vm / "run/qemu.pid"
    adj = None
    if pid.exists():
        adj = int(Path(f"/proc/{pid.read_text().strip()}/oom_score_adj").read_text())
        subprocess.run(["kill", pid.read_text().strip()]); pid.unlink()
    return p, int((tmp_path / "notes").read_text()) if (tmp_path / "notes").exists() else None, adj


def test_a_vm_starts_when_a_quarter_of_the_pcs_memory_stays_free_beside_it(tmp_path):
    p, size, adj = start_vm(tmp_path, available=6144 + 7884, LAB_MEM_RESERVE_MB=str(31539 - 6144))
    assert (p.returncode, size, adj) == (0, 6144, 600), p.stderr                          # 600: before the people's programs (200 and less), after the lab's builds (1000)
    assert "mem=6144" in (tmp_path / "lab/vms/tgos-x/logs/boots.log").read_text()


def test_a_vm_waits_and_does_not_shrink_when_the_people_need_their_memory(tmp_path):
    p, size, _ = start_vm(tmp_path, available=6144 + 7883, LAB_MEM_RESERVE_MB=str(31539 - 6144))
    assert p.returncode == 1 and size is None and "this PC's people to need less" in p.stderr
    assert start_vm(tmp_path, available=6144 + 7883, LAB_MEM_RESERVE_MB=str(31539 - 6144), LAB_KEEP_FREE_MB="4000")[1] == 6144


def test_a_vm_still_shrinks_to_the_labs_own_share_and_the_record_says_so(tmp_path):
    p, size, _ = start_vm(tmp_path, available=30000, LAB_MEM_RESERVE_MB=str(31539 - 4000))
    assert size == 4000 and "starts with 4000 MiB instead of 6144" in p.stderr and "mem=4000" in (tmp_path / "lab/vms/tgos-x/logs/boots.log").read_text()
    p, size, _ = start_vm(tmp_path, available=30000, LAB_MEM_RESERVE_MB=str(31539 - 2000))
    assert p.returncode == 1 and size is None and "needs 6144 MiB: waiting up to 0s for another VM to stop" in p.stderr


def test_a_vm_starts_the_old_bios_way_only_when_it_is_told_to(tmp_path):
    """LAB_FIRMWARE=bios: without the two chips of OVMF, QEMU starts its SeaBIOS."""
    for more, chips in (({}, 2), ({"LAB_FIRMWARE": "bios"}, 0)):
        p, size, _ = start_vm(tmp_path, available=30000, LAB_MEM_RESERVE_MB="0", **more)
        assert p.returncode == 0 and size == 6144, p.stderr
        assert (tmp_path / "lab/asked").read_text().count("if=pflash") == chips


def test_on_a_machine_of_our_own_a_vm_needs_no_room_for_people_and_is_not_put_first(tmp_path):
    p, size, adj = start_vm(tmp_path, available=100, mark=False)
    before = int(Path("/proc/self/oom_score_adj").read_text())
    assert p.returncode == 0 and size == 6144 and adj in (-900, before), p.stderr        # -900 where the test may lower it, else what it was


def test_no_lab_script_sets_the_order_by_itself():
    for f in (ROOT / "lab").glob("**/*.sh"):
        lines = [line for line in f.read_text().splitlines() if "oom_score_adj" in line and not line.lstrip().startswith("#")]
        assert not lines or f.name == "lib.sh", f"{f.name}: use vm_oom"
    assert "vm_oom() { local p; for p in $(pgrep -f \"process=tgos-$1\"); do echo $(( LAB_PC ? 600 : -900 ))" in (ROOT / "lab/lib.sh").read_text()


# --- tools/capped.sh

SCOPE = r'''
# a stand-in for systemd-run: notes its options, makes the scope's files with the limits that the test wants the kernel to show, and runs the command. As the real one
# (systemd 254 and later) it replaces variables in the command's words unless it is told not to.
expand=1; while [[ "$1" != -- ]]; do echo "$1" >>"$NOTES"; [[ "$1" != --expand-environment=no ]] || expand=0; shift; done; shift
own=$(sed -n "s/^0:://p" /proc/self/cgroup); d=$PC_CGROUP$own; mkdir -p "$d"
echo "$SHOWN" >"$d/memory.max"; echo "${SWAP:-0}" >"$d/memory.swap.max"; cp "$PC_CGROUP/slice.max" "$d/../memory.max"; echo 0 >"$d/../memory.swap.max"
[[ $expand == 0 ]] || set -- "${@//\$[A-Za-z0-9]/}"
exec "$@"
'''
SED = r'''[[ "$*" != *"/proc/self/cgroup" ]] || { echo "${OWN:-/user.slice/user-1000.slice/user@1000.service/tgoswork.slice/run-1.scope}"; exit; }
exec /usr/bin/sed "$@"
'''


def capped(tmp_path, *args, shown=1024, env=None, slice_shown=None, **more):
    env = env or pc(tmp_path)
    tool(tmp_path, "systemd-run", SCOPE); tool(tmp_path, "sed", SED)
    tool(tmp_path, "systemctl", 'echo "systemctl $*" >>"$NOTES"; for w; do case "$w" in MemoryMax=*M) w=${w#MemoryMax=}; echo $(( ${SLICE_SHOWN:-${w%M}} * 1048576 )) >"$PC_CGROUP/slice.max" ;; esac; done\n')
    (tmp_path / "notes").unlink(missing_ok=True)
    shown = str(shown << 20) if isinstance(shown, int) else shown
    return subprocess.run([ROOT / "tools/capped.sh", *map(str, args)], capture_output=True, text=True,
                          env={**env, "SHOWN": shown, **({"SLICE_SHOWN": str(slice_shown)} if slice_shown else {}), **more})


def test_the_command_runs_with_its_words_and_its_exit_code(tmp_path):
    p = capped(tmp_path, "bash", "-c", 'printf "<%s>" "$@"; exit 7', "x", "two words", "$HOME", "", "$1 > 5 ${d}/* $$")
    assert (p.returncode, p.stdout) == (7, "<two words><$HOME><><$1 > 5 ${d}/* $$>"), p.stderr
    notes = (tmp_path / "notes").read_text().splitlines()                                # systemctl's words stand in one line
    for option in ("--scope", "--collect", "--expand-environment=no", "--slice=tgoswork.slice", "MemoryMax=1024M", "MemorySwapMax=0"):
        assert option in notes
    assert ("--system" if os.geteuid() == 0 else "--user") in notes
    p = capped(tmp_path, "bash", "-c", "nice; cat /proc/self/oom_score_adj; echo $max", max="mine")
    assert p.stdout.split() == [str(min(19, os.nice(0) + 10)), "1000", "mine"]


def test_a_crash_leaves_no_record_that_the_person_at_the_pc_is_told_about(tmp_path):
    """The kernel gives a crash to systemd-coredump whatever the limit is, except when it is 1 byte."""
    p = capped(tmp_path, sys.executable, "-c", "import resource; print(*resource.getrlimit(resource.RLIMIT_CORE))")
    assert p.stdout.split() == ["1", "1"], p.stderr


@pytest.mark.parametrize("env", [{"shown": "max"}, {"shown": 2048}, {"SWAP": "max"}, {"slice_shown": 9000}, {"OWN": "/user.slice/user-1000.slice/session-3.scope"}])
def test_without_the_kernels_word_for_the_limit_nothing_starts(tmp_path, env):
    p = capped(tmp_path, "touch", tmp_path / "ran", **env)
    assert p.returncode == 125 and not (tmp_path / "ran").exists()


def test_without_systemds_yes_to_the_shared_limit_nothing_starts(tmp_path):
    env = pc(tmp_path)
    capped(tmp_path, "true", env=env)
    tool(tmp_path, "systemctl", "exit 1\n")
    p = subprocess.run([ROOT / "tools/capped.sh", "touch", tmp_path / "ran"], capture_output=True, text=True, env={**env, "SHOWN": str(1 << 30)})
    assert p.returncode == 125 and not (tmp_path / "ran").exists()


@pytest.mark.parametrize("mib", [199, 4097, 99999])
def test_no_bigger_and_no_smaller_limits(tmp_path, mib):
    assert capped(tmp_path, mib, "true").returncode == 125 and not (tmp_path / "notes").exists()


@pytest.mark.parametrize("program", ["sudo", "/usr/bin/podman", "flatpak", "systemd-run"])
def test_a_program_that_leaves_the_limit_is_refused(tmp_path, program):
    p = capped(tmp_path, program, "true")
    assert p.returncode == 125 and "outside this limit" in p.stderr and not (tmp_path / "notes").exists()


def shared(tmp_path) -> int:
    return int((tmp_path / "cg/slice.max").read_text()) >> 20


def test_all_commands_share_what_the_project_may_use(tmp_path):
    assert capped(tmp_path, 4096, "true", shown=4096).returncode == 0
    assert shared(tmp_path) == 8192


@pytest.mark.parametrize("kind", ["game", "wine"])
def test_while_a_game_runs_all_commands_together_have_one_gib(tmp_path, kind):
    env = pc(tmp_path, **{kind: True})
    p = capped(tmp_path, 1025, "true", shown=1025, env=env)
    assert p.returncode == 125 and "a game runs" in p.stderr and not (tmp_path / "notes").exists()
    assert capped(tmp_path, "true", env=env).returncode == 0
    assert shared(tmp_path) == 1024


def test_beside_the_lab_the_commands_have_what_it_leaves(tmp_path):
    env = pc(tmp_path, lab=7168 << 20)
    assert "the lab runs, with 7168 MiB" in capped(tmp_path, 2048, "true", shown=2048, env=env).stderr
    assert capped(tmp_path, "true", env=env).returncode == 0
    assert shared(tmp_path) == 1024
    (tmp_path / f"cg/machine.slice/libpod-{ID}.scope/memory.max").write_text("max\n")      # a lab without a limit: nothing is left
    assert capped(tmp_path, "true", env=env).returncode == 125


USERS, ROOTS = "user.slice/user-1000.slice/user@1000.service/tgoswork.slice", "tgoswork.slice"


def runs(tmp_path, where: str, mib, populated=1, n=1) -> None:
    """A command of tools/capped.sh that runs already, on the user's or on root's side."""
    scope = tmp_path / "cg" / where / f"run-r{n}.scope"
    scope.mkdir(parents=True, exist_ok=True)
    (scope / "memory.max").write_text("max\n" if mib == "max" else f"{mib << 20}\n"); (scope / "cgroup.events").write_text(f"populated {populated}\nfrozen 0\n")
    (scope.parent / "memory.max").write_text(f"{8192 << 20}\n"); (scope.parent / "cgroup.events").write_text("populated 1\nfrozen 0\n")


@pytest.mark.parametrize("where", [USERS, ROOTS])
def test_the_limits_of_all_commands_add_up_to_the_projects_share(tmp_path, where):
    env = pc(tmp_path)
    runs(tmp_path, where, 4096); runs(tmp_path, where, 1000, n=2)
    p = capped(tmp_path, 3193, "true", shown=3193, env=env)
    assert p.returncode == 125 and "other commands of ours may use 5096" in p.stderr and not (tmp_path / "notes").exists()
    assert capped(tmp_path, 3096, "true", shown=3096, env=env).returncode == 0
    runs(tmp_path, where, 4096, populated=0)                                              # ended, but systemd has not cleaned up yet
    assert capped(tmp_path, 3193, "true", shown=3193, env=env).returncode == 0
    runs(tmp_path, where, "max")
    assert capped(tmp_path, 200, "true", shown=200, env=env).returncode == 125


def test_in_a_game_a_command_that_runs_already_counts(tmp_path):
    env = pc(tmp_path, game=True)
    runs(tmp_path, USERS, 800)
    assert capped(tmp_path, 300, "true", shown=300, env=env).returncode == 125
    assert capped(tmp_path, 200, "true", shown=200, env=env).returncode == 0
    assert shared(tmp_path) == 1024


def test_the_lab_does_not_start_beside_commands_that_hold_too_much(tmp_path):
    env = pc(tmp_path)
    runs(tmp_path, USERS, 1025)
    for words in (["start", tmp_path], ["again"]):
        p, asked = lab(tmp_path, *words, env=env)
        assert p.returncode == 1 and "1025 MiB" in p.stderr and not asked
    assert lab(tmp_path, "build", env=env)[0].returncode == 0
    runs(tmp_path, USERS, 1024)
    assert lab(tmp_path, "again", env=env)[0].returncode == 0
    runs(tmp_path, USERS, 4097)
    assert lab(tmp_path, "build", env=env)[0].returncode == 1
    p, asked = lab(tmp_path, "build", env=pc(tmp_path, lab=7168 << 20))
    assert p.returncode == 1 and "the lab runs" in p.stderr and not asked
