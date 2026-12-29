"""image/build/kernel-check.py: a base whose kernel lacks what the guards, the memory guard or a parameter of Protected Gaming Mode need stops the build (KI-558). Before, the image was built, and the PC started
without that part."""
import shutil
import struct
import subprocess
import sys

import pytest
from test_bootentries import OGC_CONFIG, _gen_kargs
from test_kernel_guards import ALL, HOOKS, PROGRAM, REPO, STRUCTS, btf
from test_memory_guard import packed

CHECK, NAME = REPO / "image/build/kernel-check.py", "7.3.9-1.fc45.x86_64"
# what the base's kernel registers: the function (of module.*: the variable), the name, and the word that the function looks for
REGISTERED = {"lockdown_param": ("lockdown", "integrity"), "sig_enforce": ("module.sig_enforce", ""), "intel_iommu_setup": ("intel_iommu=", "on"), "parse_amd_iommu_options": ("amd_iommu=", "force_isolation"),
              "iommu_set_def_domain_type": ("iommu.passthrough", ""), "iommu_dma_setup": ("iommu.strict", ""), "parse_efi_cmdline": ("efi", "noruntime"), "lsm_choose_lsm": ("lsm=", ""),
              "early_proc_mem_force_override": ("proc_mem.force_override", "ptrace"), "policy_setup": ("ima_policy=", "critical_data"), "module_blacklist": ("module_blacklist", "")}
SETTINGS = ("kexec_load_disabled", "ptrace_scope", "kptr_restrict", "dmesg_restrict", "unprivileged_bpf_disabled", "perf_event_paranoid")
WORDS = [(function, word) for function, (_, word) in REGISTERED.items() if word and function != "parse_efi_cmdline"]
PARAMETERS = [word for line in (REPO / "data/protected-kargs.conf").read_text().splitlines() if (word := line.split("#")[0].strip()) and not word.startswith(("tgos.", "systemd."))]
EARLY = b"\0no_disable_early_pci_dma\0"
YAMA = "ffffffff841122c0 t ptracer_relations\nffffffff85017c88 b ptracer_relations_lock\n"


def kernel_with(registered, settings):
    """The sections and the symbols of a kernel that registers these. Every name and every word stands there for other reasons too, whole and as the end of another one: as "lockdown", "lsm" and "integrity" name
    parts of the kernel, "intel_iommu" ends "detect_intel_iommu", and "kptr_restrict" is a name that modules ask for."""
    start, inside, symbols = 0xFFFFFFFF82A00000, b"\0", ""

    def put(what: bytes, symbol="") -> int:
        nonlocal inside, symbols
        here, inside = start + len(inside), inside + what
        symbols += f"{here:x} t {symbol}\n" if symbol else ""
        return here

    def code(function: str, names: int):
        put(b"\x48\xC7\xC7" + struct.pack("<I", names & 0xFFFFFFFF) + b"\xC3", function)                         # mov $names,%rdi; ret

    for text, word in REGISTERED.values():
        put(b"%b\0also_%b\0also_%b\0" % (*[text.rstrip("=").encode()] * 2, word.encode()))
    put(b"".join(b"also_%b\0%b_too\0" % (it.encode(), it.encode()) for it in SETTINGS) + b"".join(b"%b\0" % it.encode() for it in settings))
    for function, (text, word) in registered.items():
        put(text.encode() + b"\0", f"__{'param' if 'module' in text else 'setup'}_str_{function}")
        at = put(b"enter_" + word.encode() + b"\0", "a_text") + 6                                                # the linker lets a word be the end of another text
        if function == "early_proc_mem_force_override":
            at = put(struct.pack("<QQ", at, 1), "proc_mem_force_table")
        put(b"\x48\xC7\xC6" + struct.pack("<I", put(b"also_%b\0" % REGISTERED[function][1].encode()) & 0xFFFFFFFF), function)      # mov $also_WORD,%rsi: a longer word is another one
        code("", at)
        code("another_function", put(REGISTERED[function][1].encode() + b"\0"))
    return [(b".rodata", start, inside), (b"__ksymtab_strings", start + len(inside), b"\0".join(it.encode() for it in ("", *SETTINGS, "")))], symbols


def check(tmp_path, types=None, registered=REGISTERED, settings=SETTINGS, early=EARLY, yama=YAMA, but=lambda sections, symbols: (sections, symbols), **more):
    """The program on a base with a made-up kernel, and with the parameters as the build makes them."""
    root = tmp_path / "root"
    kernel = root / "usr/lib/modules" / NAME
    kernel.mkdir(parents=True)
    sections, symbols = but(*kernel_with(registered, settings))
    (kernel / "vmlinuz").write_bytes(packed(types or btf(**more), more=sections, behind=early))
    (kernel / "System.map").write_text(symbols + yama)
    done, made = _gen_kargs(tmp_path, OGC_CONFIG)
    assert done.returncode == 0, done
    for file, to in ((PROGRAM, "usr/libexec/tgos/tgos-kernel-guards"), (made, "usr/lib/bootc/kargs.d/10-tgos-protected.toml")):
        (root / to).parent.mkdir(parents=True)
        shutil.copy(file, root / to)
    return subprocess.run([sys.executable, "-B", CHECK, "--root", root], capture_output=True, text=True, timeout=120)


def test_a_kernel_that_has_everything_passes_and_the_program_says_what_it_did_not_look_for(tmp_path):
    done = check(tmp_path)
    assert (done.returncode, done.stderr) == (0, ""), done
    assert done.stdout.splitlines() == ["kernel-check: " + line for line in (
        "the name is registered, and its code names the value: lockdown=integrity intel_iommu=on amd_iommu=force_isolation proc_mem.force_override=ptrace ima_policy=critical_data",
        "the name is registered, the value was not looked for: module.sig_enforce=1 iommu.passthrough=0 iommu.strict=1 lsm=lockdown,yama,integrity,selinux,bpf,landlock,ipe module_blacklist=ryzen_smu",
        "a setting with the last part of the name is there, its folder and the value were not looked for: sysctl.kernel.kexec_load_disabled=1 sysctl.kernel.yama.ptrace_scope=1 sysctl.kernel.kptr_restrict=1 "
        "sysctl.kernel.dmesg_restrict=1 sysctl.kernel.unprivileged_bpf_disabled=1 sysctl.kernel.perf_event_paranoid=2",
        "the name is registered, and the value is there as a text: efi=disable_early_pci_dma", "not for the kernel, and not looked for: systemd.import_credentials=no tgos.mode=protected",
        "every guard fits the kernel, and Yama's list has its name")]


def without(kind, member):
    return {"structs": STRUCTS | {kind: {name: at for name, at in STRUCTS[kind].items() if name != member}}}


@pytest.mark.parametrize("change, guards, says", [
    ({"hooks": {hook: n for hook, n in HOOKS.items() if hook != "perf_event_open"}}, ["perf"], "there is no 'bpf_lsm_perf_event_open'"),
    ({"hooks": HOOKS | {"socket_create": 5}}, ["sockets"], "this kernel asks socket_create with 5 arguments and not with 4"),
    (without("sock_common", "skc_net"), ["traffic", "options"], "there is no 'skc_net'"),
    (without("super_block", "s_user_ns"), ["binderfs"], "there is no 's_user_ns'"),
    (without("cred", "cap_effective"), ["perf", "traffic", "modules", "options"], "there is no 'cap_effective'"),
    (without("cred", "euid"), ["sockets"], "there is no 'euid'")],                                               # asked for only where crypto-sockets is closed
    ids=["a hook is gone", "other arguments", "a member of two guards", "a member of one", "a member of four", "a member for one thing that is closed"])
def test_each_guard_that_does_not_fit_is_named(tmp_path, change, guards, says):
    done = check(tmp_path, **change)
    assert (done.returncode, done.stdout) == (1, "")
    assert done.stderr.splitlines() == [f"kernel-check: kernel {NAME}: the guard {name}, which closes {', '.join(sorted(ALL[name]))}, does not fit: {says}" for name in guards]


@pytest.mark.parametrize("yama", [YAMA.replace("ptracer_relations\n", "ptracer_relations.llvm.77\n"), YAMA.replace("t ptracer_relations\n", "t yama_relations\n"), YAMA + YAMA],
                         ids=["with an ending", "another name", "twice"])
def test_yamas_list_has_to_have_its_name_once(tmp_path, yama):
    done = check(tmp_path, yama=yama)
    assert done.returncode == 1 and done.stderr == f"kernel-check: kernel {NAME}: System.map does not have Yama's list ptracer_relations once, which the memory guard needs\n"
    assert '" ptracer_relations\\n"' in (REPO / "image/build/memory-guard.c").read_text()                          # that is what the memory guard looks for


@pytest.mark.parametrize("parameter", PARAMETERS)
def test_a_parameter_that_the_kernel_no_longer_has_is_named(tmp_path, parameter):
    name = parameter.split("=")[0]
    if name.startswith("sysctl."):
        name = name.split(".")[-1]
        says, change = f"it has no setting {name!r}", {"settings": [it for it in SETTINGS if it != name]}
    else:
        says, change = f"it does not register the name {name!r}", {"registered": {function: ("not_" * (text.rstrip("=") == name) + text, word) for function, (text, word) in REGISTERED.items()}}
    done = check(tmp_path, **change)
    assert done.returncode == 1 and len(done.stderr.splitlines()) == 1 and done.stderr.startswith(f"kernel-check: kernel {NAME}: {says}, for the parameter {parameter.split('=')[0]}=")


@pytest.mark.parametrize("function, word", WORDS)
def test_a_word_that_the_parameters_function_no_longer_looks_for_is_named(tmp_path, function, word):
    done = check(tmp_path, registered=REGISTERED | {function: (REGISTERED[function][0], "another")})
    assert done.returncode == 1 and done.stderr == f"kernel-check: kernel {NAME}: its function {function}() does not name the word {word!r}, for the parameter {REGISTERED[function][0].rstrip('=')}={word}\n"


def test_the_word_of_efi_stands_beside_the_packed_kernel(tmp_path):
    done = check(tmp_path, early=b"\0no_disable_early_pci_dma_x\0")
    assert done.returncode == 1 and done.stderr == f"kernel-check: kernel {NAME}: it does not have the word 'disable_early_pci_dma', for the parameter efi=disable_early_pci_dma\n"


@pytest.mark.parametrize("change", [{"unknown": 33}, {"but": lambda sections, symbols: (sections[1:], symbols)}], ids=["types of a later kind", "no .rodata"])
def test_a_kernel_that_describes_itself_in_another_way_stops_the_build_without_a_traceback(tmp_path, change):
    done = check(tmp_path, **change)
    assert done.returncode == 1 and done.stderr.startswith("kernel-check: ") and "Traceback" not in done.stderr and len(done.stderr.splitlines()) == 1


def test_a_function_with_another_name_is_named(tmp_path):
    """As another compiler may write it. What else is missing is said, too."""
    done = check(tmp_path, but=lambda sections, symbols: (sections, symbols.replace(" t lockdown_param\n", " t lockdown_param.llvm.123\n")), yama="")
    assert done.returncode == 1 and done.stderr.splitlines() == [f"kernel-check: kernel {NAME}: {what}" for what in (
        "System.map does not have Yama's list ptracer_relations once, which the memory guard needs", "System.map does not have its function lockdown_param(), for the parameter lockdown=integrity")]


def test_the_build_asks_when_the_guards_and_the_parameters_are_in_place():
    build = (REPO / "image/build/build.sh").read_text()
    line = 'python3 "$CTX/image/build/kernel-check.py"\n'
    assert build.count("\n" + line) == 1 and max(build.index('install -m "$mode" "$CTX/image/files/$f"'), build.index("image/build/gen-kargs.py")) < build.index(line) < build.index("build/build-initramfs.sh\"")
