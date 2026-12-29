#!/usr/bin/python3 -I
"""The memory guard's instructions for the image's own kernel, as C (KI-385, D-345). image/build/build-initramfs.sh writes them into the program tgos-memory-guard (memory-guard.c), which puts them
into the kernel in the initramfs of Protected Gaming Mode.

    memory-guard.py /usr/lib/modules/VERSION/vmlinuz /usr/libexec/tgos/tgos-kernel-guards > memory-guard.h

Four programs of the kind "BPF LSM" on the root cgroup, so they hold for every process:

    ptrace_access_check   no program reads or changes the memory of another program's process, attaches to it or takes its open files, and root is no exception. It may only where the kernel's own rule
                          for programs without rights (Yama, kernel.yama.ptrace_scope=1) lets it, whatever that setting says now and whatever rights it has: when it started the other one, when the other
                          one named it (PR_SET_PTRACER, as every program in Wine names Wine's server), or when it traces it already. And both must belong to the same account. Left out: questions that show
                          no memory (PTRACE_MODE_READ), which crash reports and lsof ask, and the service of Easy Anti-Cheat.
    sb_kern_mount         nobody mounts debugfs, where AMD's graphics driver shows root the memory that the card uses, a game's too (D-348). The drivers go on making their folders there
    bpf                   nobody takes these programs out again
    bpf_prog_load         nobody puts a program beside them that would answer for them

Numbers and places come from the kernel's own description of its types, so a kernel that has others stops the build of the image.
"""
import importlib.machinery
import importlib.util
import struct
import sys
from pathlib import Path

# include/linux/ptrace.h; include/uapi/linux/bpf.h: enum bpf_cmd, enum bpf_attach_type, and where union bpf_attr has the attach type (of BPF_PROG_DETACH; of BPF_PROG_LOAD) and the hook
MODE_ATTACH, PROG_DETACH, MODIFY_RETURN, LSM_CGROUP, DETACH_TYPE, LOAD_TYPE, LOAD_HOOK = 2, 9, 26, 43, 8, 68, 108
SERVICE = b"easyanticheat_eos.service"                                         # of Easy Anti-Cheat; its group of processes has this name, too. Whether it reads the game's memory itself is not published
LIST = 0x74676F73                                                              # stands for the place of Yama's list `ptracer_relations`, which only the running kernel knows (/proc/kallsyms)
IMM64, STORE, IF_REG, IF_NOT_REG, IF_REG_32, IF_NOT_REG_32, READ_STRING = 0x18, 0x7A, 0x1D, 0x5D, 0x1E, 0x5E, 115
DEBUGFS_MAGIC = 0x64626720                                                     # include/uapi/linux/magic.h
UNLESS_ENDLESS = 0xE5                                                          # may_goto: goes on, and leaves a loop that has no end after some millions of rounds; the kernel's checker wants it in each
WANTED = {"task_struct", "cred", "css_set", "cgroup", "kernfs_node", "ptrace_relation", "super_block"}


def guards_program(path: str):
    """tgos-kernel-guards, for its reader of the kernel's types and its assembler."""
    sys.dont_write_bytecode = True
    loader = importlib.machinery.SourceFileLoader("tgos_kernel_guards", path)
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader("tgos_kernel_guards", loader))
    loader.exec_module(module)
    module.Btf.WANTED = module.Btf.WANTED | WANTED
    return module


def attach(g, btf) -> list:
    task, cred, relation = (btf.structs[name] for name in ("task_struct", "cred", "ptrace_relation"))
    if not all(relation[member] <= 16 for member in ("tracer", "tracee", "invalid")):
        raise ValueError("this kernel's Yama keeps more about a program that another one named than the 24 bytes that are read here")

    def climbs(label: str, start: int, same: tuple) -> list:
        """From the process in START up through those that started it; SAME compares register 1 with the one that is looked for."""
        return [(g.COPY, 1, start, 0, 0), label, (UNLESS_ENDLESS, 0, 0, "no", 0), (g.LOAD64, 1, 1, task["group_leader"], 0), same, (g.LOAD64, 1, 1, task["real_parent"], 0),
                (g.LOAD32, 2, 1, task["pid"], 0), (g.IF_NOT, 2, 0, label, 0)]
    name = SERVICE.ljust(-len(SERVICE) // 4 * -4, b"\0")
    return [
        (g.LOAD64, 2, 1, 8, 0), (g.IF_BIT, 2, 0, "memory", MODE_ATTACH), (g.GO, 0, 0, "yes", 0),
        "memory", (g.LOAD64, 6, 1, 0, 0), (g.CALL, 0, 0, 0, g.CURRENT_TASK), (g.COPY, 7, 0, 0, 0),          # 6: whose memory; 7: who asks
        (g.LOAD64, 1, 7, task["cred"], 0), (g.LOAD32, 8, 1, cred["euid"], 0), (g.LOAD64, 1, 6, task["real_cred"], 0), (g.LOAD32, 1, 1, cred["uid"], 0), (IF_NOT_REG_32, 8, 1, "another account", 0),
        (g.LOAD32, 1, 6, task["ptrace"], 0), (g.IF, 1, 0, "not traced", 0),
        (g.LOAD64, 1, 6, task["parent"], 0), (g.LOAD32, 1, 1, task["tgid"], 0), (g.LOAD32, 2, 7, task["tgid"], 0), (IF_REG_32, 1, 2, "yes", 0),
        "not traced", (g.LOAD32, 1, 7, task["tgid"], 0), (g.IF, 1, 0, "no", 1),                              # systemd started everybody
        (g.LOAD64, 7, 7, task["group_leader"], 0), *climbs("started it", 6, (IF_REG, 1, 7, "yes", 0)),
        (g.LOAD64, 6, 6, task["group_leader"], 0), (IMM64, 9, 0, 0, LIST), (0, 0, 0, 0, 0),
        "next", (UNLESS_ENDLESS, 0, 0, "no", 0), (g.COPY, 1, 10, 0, 0), (g.ADD, 1, 0, 0, -8), (g.SET, 2, 0, 0, 8), (g.COPY, 3, 9, 0, 0), (g.CALL, 0, 0, 0, g.READ_KERNEL), (g.IF_NOT, 0, 0, "no", 0), (g.LOAD64, 9, 10, -8, 0),
        (IMM64, 1, 0, 0, LIST), (0, 0, 0, 0, 0), (IF_REG, 9, 1, "no", 0),                                    # back at the list's head: nobody was named
        (g.COPY, 1, 10, 0, 0), (g.ADD, 1, 0, 0, -32), (g.SET, 2, 0, 0, 24), (g.COPY, 3, 9, 0, 0), (g.ADD, 3, 0, 0, -relation["node"]), (g.CALL, 0, 0, 0, g.READ_KERNEL), (g.IF_NOT, 0, 0, "no", 0),
        (g.LOAD32, 1, 10, -32 + relation["invalid"], 0), (g.AND, 1, 0, 0, 1), (g.IF_NOT, 1, 0, "next", 0), (g.LOAD64, 1, 10, -32 + relation["tracee"], 0), (IF_NOT_REG, 1, 6, "next", 0),
        (g.LOAD64, 9, 10, -32 + relation["tracer"], 0), (g.IF, 9, 0, "yes", 0),                     # 0: it named everybody (of its account)
        *climbs("was named", 7, (IF_REG, 1, 9, "yes", 0)), (g.GO, 0, 0, "no", 0),
        "another account", (g.IF_NOT, 8, 0, "no", 0), *[(STORE, 10, 0, at, 0) for at in (-32, -24, -16, -8)],
        (g.LOAD64, 3, 7, task["cgroups"], 0), (g.LOAD64, 3, 3, btf.structs["css_set"]["dfl_cgrp"], 0), (g.LOAD64, 3, 3, btf.structs["cgroup"]["kn"], 0), (g.LOAD64, 3, 3, btf.structs["kernfs_node"]["name"], 0),
        (g.COPY, 1, 10, 0, 0), (g.ADD, 1, 0, 0, -32), (g.SET, 2, 0, 0, 32), (g.CALL, 0, 0, 0, READ_STRING),
        *[line for at in range(0, len(name), 4) for line in ((g.LOAD32, 1, 10, at - 32, 0), (g.IF_NOT_32, 1, 0, "no", int.from_bytes(name[at:at + 4], "little")))],
    ]


def not_debugfs(g, btf) -> list:
    return [(g.LOAD64, 1, 1, 0, 0), (g.LOAD64, 1, 1, btf.structs["super_block"]["s_magic"], 0), (g.IF, 1, 0, "no", DEBUGFS_MAGIC)]


def stays_in(g, btf) -> list:
    return [(g.LOAD64, 2, 1, 0, 0), (g.IF_NOT_32, 2, 0, "yes", PROG_DETACH), (g.LOAD64, 1, 1, 8, 0), (g.LOAD32, 1, 1, DETACH_TYPE, 0), (g.IF_32, 1, 0, "no", LSM_CGROUP)]


def stays_alone(g, btf) -> list:
    """A later program on the same hook could turn a no into a yes (bpf_set_retval), and one in front of security_bpf() could answer instead of it with a number above 0, which __sys_bpf() takes for a yes."""
    return [(g.LOAD64, 1, 1, 8, 0), (g.LOAD32, 2, 1, LOAD_TYPE, 0), (g.LOAD32, 3, 1, LOAD_HOOK, 0), (g.IF_32, 2, 0, "beside", LSM_CGROUP), (g.IF_NOT_32, 2, 0, "yes", MODIFY_RETURN),
            (g.IF_32, 3, 0, "no", btf.functions["security_bpf"][0]), (g.GO, 0, 0, "yes", 0), "beside", *[(g.IF_32, 3, 0, "no", btf.hook(hook, arguments)) for hook, arguments, _ in GUARDS]]


# in the order in which they are put in: after the last one, nothing can be put on these hooks anymore
GUARDS = (("ptrace_access_check", 2, attach), ("sb_kern_mount", 1, not_debugfs), ("bpf", 4, stays_in), ("bpf_prog_load", 4, stays_alone))


def instructions(g, btf, lines) -> bytes:
    """On a cgroup a program answers 1 for yes and 0 for no (-EPERM), and a no of the one before it stands."""
    return g.assemble(lines(g, btf) + ["yes", (g.SET, 0, 0, 0, 1), (g.GO, 0, 0, "end", 0), "no", (g.SET, 0, 0, 0, 0), "end", (g.EXIT, 0, 0, 0, 0)])


def unpacked(vmlinuz: bytes) -> bytes:
    """The kernel out of the file that the PC starts (Documentation/arch/x86/boot.rst: setup_sects, payload_offset, payload_length)."""
    if vmlinuz[0x202:0x206] != b"HdrS":
        raise ValueError("this is not a kernel for x86")
    offset, length = struct.unpack_from("<II", vmlinuz, 0x248)
    start = ((vmlinuz[0x1F1] or 4) + 1) * 512 + offset
    packed = vmlinuz[start:start + length]
    if packed[:4] != b"\x28\xB5\x2F\xFD":
        raise ValueError("the kernel is not packed with zstd")
    try:
        from compression.zstd import ZstdDecompressor
    except ImportError:                                                        # Python 3.13, outside of the image
        from backports.zstd import ZstdDecompressor
    return ZstdDecompressor().decompress(packed)


def sections(kernel: bytes) -> dict[str, tuple[int, int, int]]:
    """The kernel's sections: at which address each one runs, where it stands in KERNEL, and its size."""
    start, entry, count, names = struct.unpack_from("<Q", kernel, 0x28)[0], *struct.unpack_from("<HHH", kernel, 0x3A)
    table = [struct.unpack_from("<IIQQQQ", kernel, start + i * entry) for i in range(count)]
    return {kernel[(at := table[names][4] + name):kernel.index(b"\0", at)].decode(): (address, place, size) for name, _, _, address, place, size in table}


def types_of(kernel: bytes) -> bytes:
    """The kernel's description of its types (section .BTF)."""
    if ".BTF" not in (found := sections(kernel)):
        raise ValueError("the kernel has no description of its types")
    _, place, size = found[".BTF"]
    return kernel[place:place + size]


def header(g, btf) -> str:
    out = [f"/* by image/build/memory-guard.py */\n#define YAMAS_LIST 0x{LIST:x}\n#define SECURITY_BPF {btf.functions['security_bpf'][0]}"]
    for hook, arguments, lines in GUARDS:
        code = instructions(g, btf, lines)
        out.append(f"static __u64 guard_{hook}[] = {{ " + ", ".join(f"0x{word:x}ULL" for word, in struct.iter_unpack("<Q", code)) + " };")
    rows = ", ".join(f'{{ "{hook}", {btf.hook(hook, arguments)}, guard_{hook}, sizeof guard_{hook} / 8 }}' for hook, arguments, _ in GUARDS)
    return "\n".join(out) + f"\nstatic const struct {{ const char *name; __u32 hook; __u64 *code; __u32 count; }} guards[] = {{ {rows} }};\n"


if __name__ == "__main__":
    program = guards_program(sys.argv[2])
    print(header(program, program.Btf(types_of(unpacked(Path(sys.argv[1]).read_bytes())))), end="")
