#!/usr/bin/python3
"""Stop the build if the base's kernel lacks something that a start of TGOS counts on (KI-558). A PC would start all the same, without that protection. Three things are looked for:

    what each guard of tgos-kernel-guards is made for, with everything closed: its hook in the kernel, how many arguments that has, and the members of the kernel's structures
    Yama's list of the programs that named another one, by the name that the memory guard looks for (memory-guard.c)
    each kernel parameter of Protected Gaming Mode: its name, and its value where that is a word (unknown_parameters() says how). The program prints which names and values it saw, and which not

No guard is put in here: whether the kernel takes them, the VM cases kernel-parts-that-no-game-needs and memory-of-games show. What a parameter does is asked neither here nor there (docs/build-and-test.md, "Changing the base").
"""
import argparse
import importlib.util
import re
import struct
import sys
import tomllib
from bisect import bisect_right
from pathlib import Path

GUARDS, PARAMETERS = "usr/libexec/tgos/tgos-kernel-guards", "usr/lib/bootc/kargs.d/10-tgos-protected.toml"


def guards_that_do_not_fit(g, btf) -> list[str]:
    bad = []
    for name, (hook, arguments, lines, closes) in g.GUARDS.items():
        try:
            btf.hook(hook, arguments)
            g.assemble(lines(btf, closes))
        except (KeyError, ValueError, struct.error) as e:
            bad.append(f"the guard {name}, which closes {', '.join(sorted(closes))}, does not fit: {'there is no ' * isinstance(e, KeyError)}{e}")
    return bad


def unknown_parameters(parameters: list[str], kernel: bytes, sections: dict, symbols: str, vmlinuz: bytes) -> tuple[list[str], dict[str, list[str]]]:
    """(what is missing, what was seen of which parameter). To look for a word anywhere in the kernel would not do: "lockdown" is a name of other things too, and "intel_iommu" the end of other names.

    The names that the kernel registers are the texts at its symbols __setup_str_FUNCTION and __param_str_NAME. FUNCTION reads the value: a word counts when its address stands in that code, or in a table that
    the code names. Of a setting of sysctl.* the last part of the name counts, as a whole text among the kernel's constants. The value of efi= is read by a part of VMLINUZ beside the packed kernel; there the word
    counts as the end of any text."""
    ends = [int(line.split()[0], 16) for line in symbols.splitlines()]         # in their order: each symbol ends where the next one begins
    known = set(ends)

    def at(address: int, end: int = 0) -> bytes:
        """What stands there: up to END, or a text."""
        for first, place, size in sections.values():
            if first and first <= address < first + size:
                start = place + address - first
                return kernel[start:start + end - address if end else kernel.index(b"\0", start)]
        return b""

    def words(address: int, tables: bool = True) -> set[bytes]:
        code = at(address, ends[bisect_right(ends, address)])
        named = {0xFFFFFFFF << 32 | int.from_bytes(code[i:i + 4], "little") for i in range(len(code) - 3)}
        return {at(it) for it in named}.union(*(words(it, False) for it in named & known if tables))

    registered = {at(int(place, 16)).rstrip(b"=").decode(): function for place, function in re.findall(r"^(\w+) \w __(?:setup|param)_str_(\S+)$", symbols, re.M)}
    _, start, size = sections[".rodata"]
    bad, seen = [], {}
    for parameter in parameters:
        name, _, value = parameter.partition("=")
        missing = ""
        if name.startswith(("tgos.", "systemd.")):
            what = "not for the kernel, and not looked for"
        elif name.startswith("sysctl."):
            what, setting = "a setting with the last part of the name is there, its folder and the value were not looked for", name.split(".")[-1]
            if kernel.find(f"\0{setting}\0".encode(), start, start + size) < 0:
                missing = f"it has no setting {setting!r}"
        elif name not in registered:
            missing = f"it does not register the name {name!r}"
        elif not value.isidentifier() or name == "module_blacklist":           # a number, a list, the name of a module
            what = "the name is registered, the value was not looked for"
        elif name == "efi":
            what = "the name is registered, and the value is there as a text"
            if value.encode() + b"\0" not in vmlinuz:
                missing = f"it does not have the word {value!r}"
        else:
            what, function = "the name is registered, and its code names the value", registered[name]
            if not (place := re.search(rf"^(\w+) \w {re.escape(function)}$", symbols, re.M)):
                missing = f"System.map does not have its function {function}()"
            elif value.encode() not in words(int(place[1], 16)):
                missing = f"its function {function}() does not name the word {value!r}"
        if missing:
            bad.append(f"{missing}, for the parameter {parameter}")
        else:
            seen.setdefault(what, []).append(parameter)
    return bad, seen


def problems(root: Path) -> list[str]:
    """What is missing. If that is nothing, it prints what was seen of the parameters."""
    spec = importlib.util.spec_from_file_location("memory_guard", Path(__file__).with_name("memory-guard.py"))
    memory_guard = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(memory_guard)
    bad = [] if (files := sorted(root.glob("usr/lib/modules/*/vmlinuz"))) else ["no kernel in /usr/lib/modules"]
    for file in files:
        g, vmlinuz, symbols = memory_guard.guards_program(str(root / GUARDS)), file.read_bytes(), file.with_name("System.map").read_text()
        kernel = memory_guard.unpacked(vmlinuz)
        found = guards_that_do_not_fit(g, g.Btf(memory_guard.types_of(kernel)))
        if symbols.count(" ptracer_relations\n") != 1:
            found.append("System.map does not have Yama's list ptracer_relations once, which the memory guard needs")
        unknown, seen = unknown_parameters(tomllib.loads((root / PARAMETERS).read_text())["kargs"], kernel, memory_guard.sections(kernel), symbols, vmlinuz)
        bad += [f"kernel {file.parent.name}: {what}" for what in found + unknown]
        if not bad:
            print("\n".join(f"kernel-check: {what}: {' '.join(which)}" for what, which in seen.items()))
    return bad


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--root", type=Path, default=Path("/"))
    try:
        found = problems(parser.parse_args().root)
    except (LookupError, OSError, TypeError, ValueError, struct.error) as e:   # a kernel that is packed, or describes itself, in another way
        found = [f"{type(e).__name__}: {e}"]
    print("\n".join(f"kernel-check: {what}" for what in found) if found else "kernel-check: every guard fits the kernel, and Yama's list has its name", file=sys.stderr if found else sys.stdout)
    sys.exit(bool(found))
