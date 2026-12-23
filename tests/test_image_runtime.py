"""Round 4 (image): Protected Gaming Mode runtime enforcement shipped by the image (scripts and units).

IMG-1  tgos-protected-hardening records boot_id and rawio_holders; its unit comment no longer claims that a mask is
       made visible by the result file and the journal.
IMG-2  tgos-protected-sysctl leaves the measured values in /run/sysctl.d/99-tgos-protected.conf, is PartOf
       systemd-sysctl.service, records boot_id; its docstring no longer claims readers it does not have.
IMG-3  tgos-protected-sysctl uses a target only if it resolves below /proc/sys and belongs to the procfs there.
L4     pre-drop CAP_SYS_RAWIO holders are recorded as pid, comm (printable only) and start time.
L5     the hardening script's cost paragraph names programs with a forced cap_sys_rawio file capability.

Review RV18-5: the tests of tgos-protected-sysctl read the genuine protected /proc/cmdline of TGOS 0.1.1 and of TGOS 0.1.8
(tests/vectors/tgos-0.1.8-protected/runtime.txt: more protected parameters, kernel 7.3.6); the `fake` fixture runs each of
them on both (ids 0.1.1 and 0.1.8). The tests of units, scripts' text and the hardening script's pieces do not use a vector.

The hardening script itself is not run here (it re-executes PID 1): its JSON writer and its read-only /proc scan run
in isolation. The scripts are loaded from image/files of this tree, or from $TGOS_TEST_IMAGE_FILES (counterfactual
runs against another tree).
"""
from __future__ import annotations

import configparser
import importlib.machinery
import importlib.util
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import pytest

import tgos.policy.cmdline  # noqa: F401  (this tree's module, cached before the script prepends /usr/lib/tgos/src)

REPO = Path(__file__).resolve().parents[1]
FILES = Path(os.environ.get("TGOS_TEST_IMAGE_FILES") or REPO / "image" / "files")
SYSCTL_SCRIPT = FILES / "usr/libexec/tgos/tgos-protected-sysctl"
HARDENING_SCRIPT = FILES / "usr/libexec/tgos/tgos-protected-hardening"
UNITS = FILES / "usr/lib/systemd/system"
BOOT_ID = "0b5e1d0c-6a7e-4c1a-9d43-5f2e8a7b9c10"
# the genuine protected command lines (runtime.txt, line 2) of TGOS 0.1.1 and of TGOS 0.1.8 (review RV18-5)
PROTECTED_LINES = {name: (REPO / "tests/vectors" / vec / "runtime.txt").read_text().splitlines()[1]
                   for name, vec in (("0.1.1", "tgos-dev-protected"), ("0.1.8", "tgos-0.1.8-protected"))}
MEASURED = [("kernel.kexec_load_disabled", "1"), ("kernel.yama.ptrace_scope", "1"), ("kernel.kptr_restrict", "1"),
            ("kernel.dmesg_restrict", "1"), ("kernel.unprivileged_bpf_disabled", "1"), ("kernel.perf_event_paranoid", "2")]


def load_sysctl_script(script: Path = SYSCTL_SCRIPT):
    """Import the script as a module without leaving bytecode next to it (image/files is installed verbatim)."""
    saved_path, saved_flag = list(sys.path), sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        loader = importlib.machinery.SourceFileLoader("tgos_protected_sysctl", str(script))
        spec = importlib.util.spec_from_loader(loader.name, loader)
        mod = importlib.util.module_from_spec(spec)
        loader.exec_module(mod)
        return mod
    finally:
        sys.path[:] = saved_path
        sys.dont_write_bytecode = saved_flag


@pytest.fixture(params=list(PROTECTED_LINES))
def fake(tmp_path, request):
    """/proc/sys as booted (systemd-sysctl has already lowered ptrace_scope to Bazzite's 0), /proc/cmdline, /run.
    f["line"] is the genuine protected command line of the vector this run is for (0.1.1 or 0.1.8)."""
    line = PROTECTED_LINES[request.param]
    ps = tmp_path / "proc_sys"
    values = {"kernel/yama/ptrace_scope": "0", "kernel/kptr_restrict": "1", "kernel/dmesg_restrict": "1",
              "kernel/kexec_load_disabled": "1", "kernel/unprivileged_bpf_disabled": "1",
              "kernel/perf_event_paranoid": "2", "kernel/random/boot_id": BOOT_ID,
              "net/ipv4/ip_local_port_range": "32768\t60999"}
    for rel, v in values.items():
        (ps / rel).parent.mkdir(parents=True, exist_ok=True)
        (ps / rel).write_text(v + "\n")
    cmdline = tmp_path / "cmdline"
    cmdline.write_text(line + "\n")
    run = tmp_path / "run"
    return {"proc_sys": ps, "cmdline": cmdline, "out": run / "tgos" / "protected-sysctl.json",
            "dropin": run / "sysctl.d" / "99-tgos-protected.conf", "boot_id": ps / "kernel/random/boot_id",
            "tmp": tmp_path, "line": line}


def run_sysctl(mod, f, line=None):
    if line is not None:
        f["cmdline"].write_text(line + "\n")
    rc = mod.main(cmdline_path=f["cmdline"], proc_sys=f["proc_sys"], out=f["out"], dropin=f["dropin"],
                  boot_id_path=f["boot_id"])
    return rc, json.loads(f["out"].read_text())


def dropin_lines(f) -> list[str]:
    return [line for line in f["dropin"].read_text().splitlines() if line and not line.startswith("#")]


def sysctl_d_apply(dirs: list[Path], proc_sys: Path) -> None:
    """Model of systemd-sysctl / `sysctl --system` (sysctl.d(5)): the *.conf files of all directories ordered by file
    name (a name in an earlier directory masks the same name later), the later assignment wins, '-' = ignore failure.
    The real tools' file order is checked in the image (evidence/fixes/round4/image/sysctl-d-order.txt)."""
    files: dict[str, Path] = {}
    for d in dirs:
        for p in sorted(d.glob("*.conf")):
            files.setdefault(p.name, p)
    for name in sorted(files):
        for raw in files[name].read_text().splitlines():
            line = raw.strip()
            if not line or line[0] in "#;":
                continue
            key, _, value = line.partition("=")
            target = proc_sys / key.strip().lstrip("-").replace(".", "/")
            if target.exists():
                target.write_text(value.strip() + "\n")


# --- IMG-2 ---------------------------------------------------------------------------------------------------------
def test_sysctl_unit_leaves_the_measured_values_in_run_sysctl_d(fake):
    """IMG-2: on a protected boot the unit restores the measured values AND writes them to
    /run/sysctl.d/99-tgos-protected.conf, so a later sysctl.d run (ujust reisub: restart systemd-sysctl) keeps
    ptrace_scope at the measured 1 instead of Bazzite's 10-default-yama-scope.conf 0."""
    mod = load_sysctl_script()
    rc, doc = run_sysctl(mod, fake)
    assert rc == 0 and doc["result"] == "ok" and doc["boot_id"] == BOOT_ID and doc["errors"] == []
    pt = next(i for i in doc["applied"] if i["sysctl"] == "kernel.yama.ptrace_scope")
    assert (pt["before"], pt["after"], pt["measured"]) == ("0", "1", "1")
    assert dropin_lines(fake) == [line for k, v in MEASURED for line in (f"{k} = {v}", f"-{k} = {v}")]
    assert doc["sysctl_d"] == {"path": str(fake["dropin"]), "written": True, "error": None, "keys": [k for k, _ in MEASURED]}
    assert oct(fake["dropin"].stat().st_mode & 0o777) == "0o644"
    assert [p.name for p in fake["dropin"].parent.iterdir()] == ["99-tgos-protected.conf"]      # no temp file left
    # `systemctl restart systemd-sysctl`: Bazzite's file says 0, the drop-in sorts later and wins
    usr = fake["tmp"] / "usr_lib_sysctl.d"
    usr.mkdir()
    (usr / "10-default-yama-scope.conf").write_text("kernel.yama.ptrace_scope = 0\n")
    (usr / "50-default.conf").write_text("kernel.sysrq = 16\nkernel.kptr_restrict = 0\n")
    sysctl_d_apply([fake["dropin"].parent, usr], fake["proc_sys"])
    assert (fake["proc_sys"] / "kernel/yama/ptrace_scope").read_text() == "1\n"
    assert (fake["proc_sys"] / "kernel/kptr_restrict").read_text() == "1\n"
    # without the drop-in (round 3) the same run lowers it again: the model really models the problem
    fake["dropin"].unlink()
    sysctl_d_apply([fake["dropin"].parent, usr], fake["proc_sys"])
    assert (fake["proc_sys"] / "kernel/yama/ptrace_scope").read_text() == "0\n"


def tuned_reapplies(dirs: list[Path], proc_sys: Path) -> None:
    """Model of TuneD's reapply_sysctl (plugins/plugin_sysctl.py of tuned 2.29.0 in the base): the files in the order of their names, a later line wins, and '-' is a part of the name."""
    files: dict[str, Path] = {}
    for d in dirs:
        for p in d.glob("*.conf"):
            files.setdefault(p.name, p)
    values = {}
    for name in sorted(files):
        for line in map(str.strip, files[name].read_text().splitlines()):
            if line and line[0] not in "#;":
                key, _, value = line.partition("=")
                values[key.strip()] = value.strip()
    for key, value in values.items():
        if (target := proc_sys / key.replace(".", "/")).exists():
            target.write_text(value + "\n")


def test_tuned_does_not_bring_the_owners_lower_value_back(fake):
    """D-244 tells the owner how General Mode gets ptrace_scope 0 back. TuneD reads that file again with the profiles Performance and Power Saver, in Protected Gaming Mode too."""
    run_sysctl(load_sysctl_script(), fake)
    etc = fake["tmp"] / "etc_sysctl.d"
    etc.mkdir()
    (etc / "60-tgos-attach.conf").write_text("kernel.yama.ptrace_scope = 0\n")
    tuned_reapplies([fake["dropin"].parent, etc], fake["proc_sys"])
    assert (fake["proc_sys"] / "kernel/yama/ptrace_scope").read_text() == "1\n"


def test_sysctl_rerun_restores_and_is_idempotent(fake):
    """What the PartOf= restart does: a second run after systemd-sysctl lowered ptrace_scope again restores it and
    rewrites the same drop-in."""
    mod = load_sysctl_script()
    run_sysctl(mod, fake)
    first = fake["dropin"].read_text()
    (fake["proc_sys"] / "kernel/yama/ptrace_scope").write_text("0\n")
    rc, doc = run_sysctl(mod, fake)
    assert rc == 0 and doc["result"] == "ok"
    assert (fake["proc_sys"] / "kernel/yama/ptrace_scope").read_text() == "1\n"
    assert fake["dropin"].read_text() == first


def test_sysctl_dropin_uses_the_last_occurrence_and_only_values_in_force(fake):
    mod = load_sysctl_script()
    line = (fake["line"] + " sysctl.kernel.yama.ptrace_scope=2 sysctl.vm.no_such_knob=1 "
            'sysctl.net.ipv4.ip_local_port_range="32768 60999" sysctl.kernel.foo= sysctl.kernel.bar')
    rc, doc = run_sysctl(mod, fake, line)
    lines = dropin_lines(fake)
    assert "-kernel.yama.ptrace_scope = 2" in lines and "-kernel.yama.ptrace_scope = 1" not in lines
    assert lines.index("-kernel.yama.ptrace_scope = 2") > lines.index("-kernel.perf_event_paranoid = 2")
    assert (fake["proc_sys"] / "kernel/yama/ptrace_scope").read_text() == "2\n"
    assert "-net.ipv4.ip_local_port_range = 32768 60999" in lines        # tab-separated read-back = same value
    assert not any("no_such_knob" in x or "kernel.foo" in x or "kernel.bar" in x for x in lines)
    # the kernel ignores a sysctl word without a value; so does the unit (no error for those)
    assert rc == 1 and doc["result"] == "error" and [e["sysctl"] for e in doc["errors"]] == ["vm.no_such_knob"]


def test_sysctl_general_boot_writes_no_dropin(fake):
    mod = load_sysctl_script()
    rc, doc = run_sysctl(mod, fake, fake["line"].replace("tgos.mode=protected", "tgos.mode=general"))
    assert rc == 0 and doc["result"] == "not-protected" and doc["boot_id"] == BOOT_ID
    assert not fake["dropin"].exists()
    assert (fake["proc_sys"] / "kernel/yama/ptrace_scope").read_text() == "0\n"


def test_sysctl_protected_anywhere_on_the_line_like_the_unit_condition(fake):
    """The unit runs when ConditionKernelCommandLine=tgos.mode=protected matches ANY word; the script used to apply
    nothing when a later tgos.mode= followed. It now uses the unit's (and tgos-protected-hardening's) rule."""
    mod = load_sysctl_script()
    rc, doc = run_sysctl(mod, fake, fake["line"] + " tgos.mode=general")
    assert rc == 0 and doc["result"] == "ok"
    assert (fake["proc_sys"] / "kernel/yama/ptrace_scope").read_text() == "1\n"


def test_sysctl_dropin_write_failure_fails_the_unit(fake):
    mod = load_sysctl_script()
    fake["dropin"].parent.parent.mkdir(parents=True)
    fake["dropin"].parent.write_text("not a directory")
    rc, doc = run_sysctl(mod, fake)
    assert rc == 1 and doc["result"] == "error" and doc["sysctl_d"]["written"] is False and doc["sysctl_d"]["error"]


def _unit(name: str) -> configparser.ConfigParser:
    cp = configparser.ConfigParser(strict=False, interpolation=None, delimiters=("=",), comment_prefixes=("#",))
    cp.optionxform = str
    cp.read_string((UNITS / name).read_text())
    return cp


def test_sysctl_unit_is_part_of_systemd_sysctl_and_may_write_run_sysctl_d():
    """IMG-2: PartOf= propagates `systemctl restart systemd-sysctl` to this unit (ordered After= it); the sandbox makes
    /run/sysctl.d writable (created by systemd with its file_contexts label) and keeps it when the unit stops."""
    u = _unit("tgos-protected-sysctl.service")
    assert u["Unit"]["PartOf"] == "systemd-sysctl.service" and u["Unit"]["After"] == "systemd-sysctl.service"
    assert u["Unit"]["ConditionKernelCommandLine"] == "tgos.mode=protected"
    svc = u["Service"]
    assert svc["RuntimeDirectory"].split() == ["tgos", "sysctl.d"] and svc["RuntimeDirectoryPreserve"] == "yes"
    assert svc["ProtectSystem"] == "strict" and svc["CapabilityBoundingSet"] == "CAP_SYS_ADMIN CAP_SYS_PTRACE"
    doc = load_sysctl_script().__doc__
    assert "read by the dashboard" not in doc and "/run/sysctl.d/99-tgos-protected.conf" in doc and "boot_id" in doc


def test_a_unit_with_a_closed_file_system_closes_run_too():
    """With ProtectKernelTunables= or ProtectControlGroups= systemd leaves /run open below ProtectSystem=strict (E-607, E-728), and there lie the loaded update and the folder for systemd's own units.
    The folders of RuntimeDirectory= stay writable. tgos-update-rule.service is still to follow."""
    open_, closed = set(), set()
    for f in [*UNITS.glob("*.service"), *(REPO / "packaging/dashboard").glob("*.service")]:
        has = set(f.read_text().splitlines())
        if "ProtectSystem=strict" in has and has & {"ProtectKernelTunables=yes", "ProtectControlGroups=yes"}:
            (closed if "ReadOnlyPaths=/run" in has else open_).add(f.name)
    assert closed >= {f"tgos-{n}.service" for n in ("attest", "crash-report", "crash-shutdown", "disk-health", "mok-check", "protected-sysctl", "status")}
    assert open_ <= {"tgos-update-rule.service"}


# --- IMG-3 ---------------------------------------------------------------------------------------------------------
def test_sysctl_refuses_targets_outside_proc_sys(fake):
    """IMG-3: `sysctl..<path>` made sysctl_path() return an absolute path, and Path('/proc/sys') / '/x' is '/x': the
    unit read and overwrote a file outside /proc/sys (live in round 3: /sys/kernel/mm/transparent_hugepage/khugepaged/
    defrag), while the kernel resolves the same word below its own proc mount. Whatever sysctl_path() returns for such
    a word, the unit must never write outside /proc/sys."""
    mod = load_sysctl_script()
    victim = fake["tmp"] / "victim"
    victim.write_text("original\n")
    assert "." not in str(victim)
    word = "sysctl." + str(victim).replace("/", ".")            # 'sysctl..tmp.pytest-....victim'
    rc, doc = run_sysctl(mod, fake, fake["line"] + f" {word}=pwned")
    assert victim.read_text() == "original\n"
    assert not any(i.get("after") == "pwned" for i in doc["applied"])
    assert "pwned" not in fake["dropin"].read_text()
    for path in (str(victim), "/proc/sys/../../etc/x", "kernel/../../x", "kernel/yama/../../../x", ""):
        f, why = mod.target_for(path, fake["proc_sys"])
        assert f is None and why.startswith("refused"), (path, why)
    f, why = mod.target_for("kernel/yama/ptrace_scope", fake["proc_sys"])
    assert f == (fake["proc_sys"] / "kernel/yama/ptrace_scope").resolve() and why == ""
    link = fake["proc_sys"] / "kernel" / "escape"
    link.symlink_to(victim)
    f, why = mod.target_for("kernel/escape", fake["proc_sys"])
    assert f is None and "outside" in why


@pytest.mark.skipif(not os.path.ismount("/proc/sys/fs/binfmt_misc"), reason="binfmt_misc not mounted on this host")
def test_sysctl_refuses_files_of_other_file_systems_below_proc_sys():
    """IMG-3: fs/binfmt_misc/* resolves below /proc/sys but belongs to the binfmt_misc file system mounted there; the
    kernel's sysctl= lookup (its own internal proc mount) never reaches it. Read-only check on the real /proc."""
    mod = load_sysctl_script()
    f, why = mod.target_for("fs/binfmt_misc/status")
    assert f is None and "another file system" in why
    f, why = mod.target_for("kernel/random/boot_id")
    assert f == Path("/proc/sys/kernel/random/boot_id") and why == ""


def test_loading_the_script_leaves_no_bytecode_in_image_files(tmp_path, monkeypatch):
    """This suite's loader must not leave bytecode next to the script. Judged in a private copy of the script's directory
    (review DS-2): a __pycache__ that another process left in, or writes into, the shared image/files can neither fail the
    test nor be deleted by it, and pytest removes the copy. The control shows that the same import does leave bytecode
    there unless the loader suppresses it, whatever PYTHONDONTWRITEBYTECODE or PYTHONPYCACHEPREFIX says."""
    monkeypatch.setattr(sys, "dont_write_bytecode", False)
    monkeypatch.setattr(sys, "pycache_prefix", None)
    guarded, control = tmp_path / "guarded" / SYSCTL_SCRIPT.name, tmp_path / "control" / SYSCTL_SCRIPT.name
    for copy in (guarded, control):
        copy.parent.mkdir()
        copy.write_bytes(SYSCTL_SCRIPT.read_bytes())
    assert load_sysctl_script(guarded).__file__ == str(guarded)
    assert [p.name for p in guarded.parent.iterdir()] == [SYSCTL_SCRIPT.name]
    assert sys.dont_write_bytecode is False                          # the loader restores the interpreter's setting
    monkeypatch.setattr(sys, "path", list(sys.path))                 # the script prepends /usr/lib/tgos/src
    loader = importlib.machinery.SourceFileLoader("tgos_protected_sysctl_control", str(control))
    loader.exec_module(importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader)))
    assert sorted(p.name for p in control.parent.iterdir()) == ["__pycache__", SYSCTL_SCRIPT.name]


# --- IMG-1 / L4 ------------------------------------------------------------------------------------------------------
def _heredoc(script: Path) -> str:
    text = script.read_text()
    return text.split("<<'PY'\n", 1)[1].split("\nPY\n", 1)[0]


def test_hardening_result_records_boot_id_and_rawio_holders(tmp_path):
    """IMG-1 / L4: the result file names the boot it describes and the pre-drop CAP_SYS_RAWIO holders as
    [{"pid", "comm", "starttime"}]; every field it had before stays (schema tgos-protected-hardening/2)."""
    out = tmp_path / "protected-hardening.json"
    holders = "467:345:plymouthd\n900::we:ird ?name\n"
    argv = [str(out), "ok", "000001ffffffffff", "000001fffffdffff", "ok", "no", "549755682815 0", "no",
            "000001fffffdffff", "no", "refused group=1 error=Permission denied", "6", "0", "DMA\nDMA\n", "",
            holders, "", BOOT_ID + "\n"]
    subprocess.run([sys.executable, "-I", "-", *argv], input=_heredoc(HARDENING_SCRIPT), text=True, check=True)
    doc = json.loads(out.read_text())
    assert doc["boot_id"] == BOOT_ID and doc["schema"] == "tgos-protected-hardening/2" and doc["result"] == "ok"
    assert doc["rawio_holders"] == [{"pid": 467, "comm": "plymouthd", "starttime": 345},
                                    {"pid": 900, "comm": "we:ird ?name", "starttime": None}]
    lock = doc["iommu_type_lock"]
    assert lock["active"] is True and lock["earlier_processes_with_cap_sys_rawio"] == ["467:plymouthd", "900:we:ird ?name"]
    for key in ("time", "dev.tty.ldisc_autoload", "iommu_groups", "iommu_group_types", "identity_groups", "problems"):
        assert key in doc
    for key in ("mechanism", "pid1_capbnd_before", "pid1_capbnd_after", "daemon_reexec", "pid1_has_cap_sys_rawio",
                "usermodehelper_bset", "usermodehelper_has_cap_sys_rawio", "self_test"):
        assert key in lock
    argv[-1] = ""                                  # boot_id unreadable -> null (a reader treats it as another boot)
    argv[15] = ""                                  # no holders -> []
    subprocess.run([sys.executable, "-I", "-", *argv], input=_heredoc(HARDENING_SCRIPT), text=True, check=True)
    doc = json.loads(out.read_text())
    assert doc["boot_id"] is None and doc["rawio_holders"] == []


def _holder_scan() -> str:
    """The script's read-only /proc scan for pre-drop CAP_SYS_RAWIO holders, with the definitions it uses."""
    text = HARDENING_SCRIPT.read_text()
    defs = [line for line in text.splitlines() if re.match(r"^(CAP_SYS_RAWIO=|UNIT=|capbnd\(\)|has_rawio\(\))", line)]
    loop = text[text.index("\nholders=()\n") + 1:]
    loop = loop[:loop.index("\ndone\n") + 6]
    return "set -uo pipefail\n" + "\n".join(defs) + "\n" + loop + 'printf "%s\\n" "${holders[@]}"\n'


def _rawio_in_bounding_set() -> bool:
    try:
        bnd = next(line.split()[1] for line in open("/proc/self/status") if line.startswith("CapBnd:"))
    except (OSError, StopIteration):
        return False
    return bool((int(bnd, 16) >> 17) & 1)


@pytest.mark.skipif(not _rawio_in_bounding_set(), reason="this process has no CAP_SYS_RAWIO in its bounding set")
def test_hardening_holder_scan_records_pid_starttime_and_printable_comm():
    """L4: the scan lists processes that still have CAP_SYS_RAWIO in their bounding set as pid:starttime:comm. A
    process picks its own comm: a newline in it must not forge another line of the list."""
    child = subprocess.Popen([sys.executable, "-I", "-c", "import time; open('/proc/self/comm', 'w').write("
                              "'x\\n4242:1:fake'); time.sleep(30)"])
    try:
        for _ in range(100):
            if Path(f"/proc/{child.pid}/comm").read_text().startswith("x\n"):
                break
            time.sleep(0.05)
        out = subprocess.run(["bash", "-c", _holder_scan()], capture_output=True, text=True, check=True).stdout
        lines = out.splitlines()
        mine = [line for line in lines if line.startswith(f"{child.pid}:")]
        stat = Path(f"/proc/{child.pid}/stat").read_text()
        start = stat[stat.rindex(")") + 2:].split()[19]
        assert mine == [f"{child.pid}:{start}:x4242:1:fake"]
        assert not any(line.startswith("4242:") for line in lines)
        assert all(re.fullmatch(r"\d+:\d*:[ -~]*", line) for line in lines)
    finally:
        child.kill()
        child.wait()


def test_hardening_unit_comment_no_longer_claims_a_mask_is_visible():
    """IMG-1: the unit said a mask is made visible by 'the result file and the journal'; a masked unit writes
    neither. The comment now says what detects it, and the script header documents the new fields."""
    text = (UNITS / "tgos-protected-hardening.service").read_text()
    assert "which the result file and the journal make visible" not in text
    assert "cannot make a mask visible" in text and "PM-2" in text and "boot_id" in text and "K-6" in text
    header = HARDENING_SCRIPT.read_text().split("set -uo pipefail")[0]
    assert '"boot_id"' in header and '"rawio_holders"' in header


def test_hardening_cost_paragraph_names_forced_file_capabilities():
    """L5 (comment only): in Protected Gaming Mode a program with a forced cap_sys_rawio file capability cannot be
    executed at all (EPERM even for root), e.g. cyclictest; the images ship none (l5_filecaps.txt)."""
    header = HARDENING_SCRIPT.read_text().split("set -uo pipefail")[0]
    flat = " ".join(line.lstrip("# ").strip() for line in header.splitlines())
    assert "cap_sys_rawio file capability cannot be executed" in flat and "EPERM" in flat and "cyclictest" in flat
    assert "bprm_caps_from_vfs_caps" in flat
