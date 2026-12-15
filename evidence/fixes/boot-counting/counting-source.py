#!/usr/bin/python3 -I
"""What greenboot-rs does with GRUB's start counter and its update trigger, read from its source at the tags that image/build/build.sh
lets through (E-177, KI-10, KI-115, KI-116).

sources/ holds, per tag, src/main.rs, all of src/lib (mod.rs, grub.rs, handler.rs, greenboot.rs, mount.rs), grub2/08_greenboot.cfg and
the units greenboot-healthcheck.service, greenboot-set-rollback-trigger.service and greenboot-success.target, as fetched from
raw.githubusercontent.com/fedora-iot/greenboot-rs/<tag>/ on 2026-12-15 (v0.16.5's Rust files equal v0.16.6's, its 08_greenboot.cfg equals
v0.16.4's; it is not kept). Also main's src/main.rs of that day (unreleased; Cargo.toml still says 0.16.7), bootupd's static GRUB
configuration and the code that joins the fragments into it (main), and GRUB's loadenv.c (rhboot/grub2, branch fedora-45).

A fact that says "only" or "not" is checked by the absence of anything else: every write of `boot_counter` in the crate's code (tests left
out), every command line of the GRUB fragment, every unit that pulls the health check in. Each fact has an expected value per tag; the
script exits with 1 if any value differs. mutants.py plants faults in a copy and shows that each one is caught.

Usage: python3 -I evidence/fixes/boot-counting/counting-source.py [SOURCES [EVIDENCE]] > evidence/fixes/boot-counting/counting-source.txt"""
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCES = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "sources"
EVIDENCE = Path(sys.argv[2]) if len(sys.argv) > 2 else HERE.parents[1]
TAGS = ["v0.16.4", "v0.16.6", "v0.16.7"]
RUST = ["main.rs", "mod.rs", "grub.rs", "handler.rs", "greenboot.rs", "mount.rs"]
WRITERS = ("set_grub_var", "set_grub_str_var", "unset_grub_var")

# The GRUB fragment's commands (comments and blank lines left out), exactly. Nothing else in it counts, sets a default or saves a variable.
FRAGMENT = [
    "insmod increment",
    'if [ -n "${boot_counter}" -a "${boot_success}" = "0" ]; then',
    'if  [ "${boot_counter}" = "0" -o "${boot_counter}" = "-1" ]; then',
    "set default=1",
    "set boot_counter=-1",
    "else",
    "decrement boot_counter",
    "fi",
    "save_env boot_counter",
    "fi",
    "set boot_success=0",
    "save_env boot_success",
]


def read(name: str) -> str:
    return (SOURCES / name).read_text()


def tests_at_end(text: str) -> bool:
    """What follows `#[cfg(test)]`, if anything, is one `mod test` or `mod tests` block up to the end of the file, so leaving it out leaves out tests only."""
    if "#[cfg(test)]" not in text:
        return True
    rest = text.split("#[cfg(test)]", 1)[1].lstrip()
    return re.match(r"mod tests? \{", rest) is not None and body(rest, 0).strip() == rest.strip()


def code(text: str) -> str:
    """The code without its test module and without comments that fill a whole line."""
    text = text.split("#[cfg(test)]", 1)[0]
    return "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("//"))


def body(text: str, start: int) -> str:
    """From `start` to the brace that closes the first block opened after it; braces inside string literals do not count."""
    depth, i, opened = 0, start, False
    while i < len(text):
        c = text[i]
        if c == '"':
            i += 1
            while i < len(text) and text[i] != '"':
                i += 2 if text[i] == "\\" else 1
        elif c == "{":
            depth, opened = depth + 1, True
        elif c == "}":
            depth -= 1
            if opened and depth == 0:
                return text[start:i + 1]
        i += 1
    return ""


def fn(text: str, name: str) -> str:
    m = re.search(r"\bfn " + name + r"\b", text)
    return body(text, m.start()) if m else ""


def fns(text: str) -> dict:
    """Every function of a file, by name."""
    return {m.group(1): body(text, m.start()) for m in re.finditer(r"\bfn (\w+)", text)}


def arm(text: str, label: str) -> str:
    """The arm of a `match` that starts with `label`, up to the brace that closes it."""
    i = text.find(label)
    return body(text, i) if i >= 0 else ""


def crate(tag: str) -> dict:
    return {f: code(read(f"{tag}-{f}")) for f in RUST}


def counter_writes(files: dict) -> list:
    """Every place in the crate's code that writes boot_counter, or writes grubenv some other way than through the three writers of
    grub.rs, as (file, function, text)."""
    found = []
    for f, text in files.items():
        for name, b in fns(text).items():
            writer = name in WRITERS and f == "grub.rs" and re.match(r"fn \w+\(key: &str,", b) is not None
            for m in re.finditer(r"\b(" + "|".join(WRITERS) + r")\(\s*([^,]*),", b if not writer else ""):
                key = m.group(2).strip()
                if key == '"boot_counter"' or not re.fullmatch(r'"\w+"', key):
                    found.append((f, name, m.group(0) + " ..."))
            reader = '.arg("list")' in b and not re.search(r'"(?:un)?set"', b)
            if re.search(r'grub2-editenv|grubenv"|"/boot/grub2', b) and not reader and not writer:
                found.append((f, name, "grub2-editenv or grubenv, not only to list"))
            for m in re.finditer(r'\.args?\([^)]*boot_counter=', b):
                found.append((f, name, "boot_counter= in a command line"))
    return sorted(set(found))


def facts(tag: str) -> dict:
    rs = crate(tag)
    main, grub, handler = rs["main.rs"], rs["grub.rs"], rs["handler.rs"]
    raw_cfg = read(f"{tag}-08_greenboot.cfg")
    cfg = [line.strip() for line in raw_cfg.splitlines() if line.strip() and not line.strip().startswith("#")]
    trigger = read(f"{tag}-greenboot-set-rollback-trigger.service")
    check = read(f"{tag}-greenboot-healthcheck.service")
    success = read(f"{tag}-greenboot-success.target")
    health = fn(main, "health_check")
    failed = arm(health, "Err(e) => {")
    passed = arm(health, "Ok(_) => {")
    staged = arm(main, "Commands::SetRollbackTrigger =>")
    grub_fallback = arm(health, "BootState::GrubFallback =>")
    normal = arm(health, "BootState::NormalBoot =>")
    first = arm(failed, "None => {")
    writes = counter_writes(rs)
    allowed = {("grub.rs", "set_boot_counter_at", 'set_grub_var("boot_counter", ...'),
               ("grub.rs", "unset_boot_counter_at", 'unset_grub_var("boot_counter", ...')}
    shown = {(f, n, re.sub(r"\(\s*", "(", t.split(",")[0]) + ", ...") for f, n, t in writes}
    callers = [(f, n) for f, t in rs.items() for n, b in fns(t).items() if re.search(r"(?<!un)set_boot_counter\(", b) and n != "set_boot_counter"]
    callers_at = [(f, n) for f, t in rs.items() for n, b in fns(t).items() if re.search(r"(?<!un)set_boot_counter_at\(", b)
                  and n not in ("set_boot_counter_at",)]
    install = re.findall(r"^(WantedBy|RequiredBy|UpheldBy)=(.*)$", check.split("[Install]", 1)[1] if "[Install]" in check else "", re.M)
    lock_words = re.compile(r"lock|finaliz|download", re.I)
    staged_reading = staged + fn(handler, "get_staged_deployment_id") + fn(handler, "get_bootc_deployment_id") \
        + fn(handler, "get_rpm_ostree_deployment_id")
    rollback = fn(handler, "handle_rollback")
    detect = fn(main, "detect_grub_fallback")
    return {
        "08_greenboot.cfg's commands are exactly the twelve listed below (one counting block; nothing else counts, sets a default or saves)":
            cfg == FRAGMENT,
        "08_greenboot.cfg ends with a newline (without one, bootupd's '### END' line lands on `save_env boot_success`)":
            raw_cfg.endswith("\n"),
        "the only writes of boot_counter in the crate's code (tests left out) are set_grub_var in set_boot_counter_at and unset_grub_var "
        "in unset_boot_counter_at; nothing else writes grubenv except grub.rs's three writers":
            shown == allowed and all(tests_at_end(read(f"{tag}-{f}")) for f in RUST),
        "set_boot_counter_at refuses to overwrite a counter that exists":
            'bail!("already set boot_counter' in fn(grub, "set_boot_counter_at"),
        "set_boot_counter_at is called only by set_boot_counter, and set_boot_counter only once: in the health check's failure branch, "
        "when no counter exists (First health check failure)":
            callers_at == [("grub.rs", "set_boot_counter")] and callers == [("main.rs", "health_check")]
            and len(re.findall(r"(?<!un)set_boot_counter\(", health)) == 1 and re.search(r"(?<!un)set_boot_counter\(", first) is not None
            and "First health check failure" in first and "match get_boot_counter()" in failed,
        "a passing check sets boot_success=1 and clears the counter; a failed check sets boot_success=0 (greenboot itself, not GRUB)":
            "set_boot_status(true)" in passed and "set_boot_status(false)" in failed
            and re.search(r'if success \{\s*set_grub_var\("boot_success", 1, grub_path\)\?;\s*unset_boot_counter_at\(grub_path\)\?;\s*'
                          r'return Ok\(\(\)\);\s*\}\s*set_grub_var\("boot_success", 0, grub_path\)\s*\}', fn(grub, "set_boot_status_at")) is not None,
        "at a shutdown with any staged deployment greenboot sets greenboot_next_deployment_id and fallback=1, and nothing else; it does not "
        "look at whether ostree's finalization is locked":
            "get_staged_deployment_id()" in staged and re.search(r"set_next_deployment_id\(&deployment_id\)\?;\s*set_fallback\(\)", staged) is not None
            and len(re.findall(r"\b(?:un)?set_\w+\(", staged)) == 2 and not lock_words.search(staged_reading)
            and re.search(r'set_grub_var\("fallback", 1, grub_path\)', fn(grub, "set_fallback_at")) is not None,
        "that runs when the trigger unit stops, which is ordered after ostree-finalize-staged (so it stops before it)":
            "ExecStop=/usr/libexec/greenboot/greenboot set-rollback-trigger" in trigger and "After=ostree-finalize-staged.service" in trigger,
        "at the next start, any other deployment than that id is taken for GRUB's fallback, written or not, and greenboot runs "
        "`bootc rollback` or `rpm-ostree rollback` (a swap of the first two) before its checks":
            "booted_id != expected_id" in detect and "default" not in detect and "UnfinalizedUpdate" not in main
            and "handle_rollback(RollbackMode::Forced)" in grub_fallback
            and re.search(r'Command::new\(deployment_cmd\)\s*\.arg\("rollback"\)', rollback) is not None,
        "a start of the expected deployment clears fallback before the checks; a passing check clears greenboot_next_deployment_id":
            "unset_fallback" in normal and "get_fallback()" in normal and "unset_next_deployment_id" in passed,
        "the health check is pulled in only by multi-user.target and greenboot-success.target, and nothing pulls that target in except "
        "the health check (no emergency or rescue shell)":
            sorted(install) == [("RequiredBy", "greenboot-success.target"), ("WantedBy", "multi-user.target")]
            and "Wants=greenboot-success.target" in check and "[Install]" not in success
            and "ExecStart=/usr/libexec/greenboot/greenboot health-check" in check,
    }


EXPECT = {"08_greenboot.cfg ends with a newline": {"v0.16.4": False}}


def expected(name: str, tag: str) -> bool:
    for prefix, values in EXPECT.items():
        if name.startswith(prefix):
            return values.get(tag, True)
    return True


def elsewhere() -> list:
    """Facts outside the tags: greenboot's main, bootupd, GRUB, and the lab's event logs. (text, value, expected)"""
    upstream = read("main-2026-12-15-main.rs")
    up_code = code(upstream)
    unfinalized = arm(up_code, "BootState::UnfinalizedUpdate =>")
    up_failed = arm(fn(upstream, "health_check"), "Err(e) => {")
    joins = read("bootupd-main-grubconfigs.rs")
    c = read("grub2-fedora-45-loadenv.c")
    loadenv = body(c, c.index("\ngrub_cmd_save_env (")) if "\ngrub_cmd_save_env (" in c else ""
    static = read("bootupd-main-grub-static-pre.cfg")
    glued = right = 0
    for p in EVIDENCE.rglob("*"):
        if p.name in ("eventlog.bin", "eventlog.yaml", "measured-boot.json") and p.is_file():
            data = p.read_bytes()
            glued += b"grub_cmd: save_env boot_success### END 08_greenboot.cfg" in data
            right += re.search(rb"grub_cmd: save_env boot_success(?!###)", data) is not None
    cited = (EVIDENCE / "M5/0.1.8/handoff-8c/vectors-7.3.6/tgos-dev-protected/eventlog.yaml").read_text()
    return [
        ("greenboot main (unreleased, 2026-12-15) sets the counter in the same one place (failure branch, no counter yet)",
         len(re.findall(r"(?<!un)set_boot_counter\(", upstream)) == 1 and re.search(r"(?<!un)set_boot_counter\(", arm(up_failed, "None => {")) is not None, True),
        ("greenboot main tells an update that was never finalized (booted deployment is the default) from a GRUB fallback and only clears the trigger",
         re.findall(r"Ok\(true\) => \{.*?Some\(BootState::(\w+)\)", fn(up_code, "classify_fallback"), re.S) == ["UnfinalizedUpdate"]
         and "unset_next_deployment_id()?;" in unfinalized and "unset_fallback()" in unfinalized and "handle_rollback" not in unfinalized, True),
        ("bootupd writes '### END <name> ###' straight after a fragment's text, with no newline of its own in front",
         re.search(r'config\.push_str\(dropin\.as_str\(\)\);\s*writeln!\(config, "### END \{name\} ###"\)', joins) is not None, True),
        ("GRUB's save_env deletes a named variable that is not set (so `save_env boot_success###` deletes nothing and saves nothing)",
         re.search(r"value = grub_env_get \(args\[0\]\);\s*if \(value\)", loadenv) is not None and "grub_envblk_delete (envblk, args[0]);" in loadenv, True),
        ("bootupd's static grub.cfg shows the menu (timeout_style=menu, timeout=1)", "set timeout_style=menu\nset timeout=1" in static, True),
        ("the cited 0.1.8 lab event log measured `save_env boot_success### END 08_greenboot.cfg`",
         'String: "grub_cmd: save_env boot_success### END 08_greenboot.cfg\\0"' in cited, True),
        (f"lab event logs under evidence/ with that glued line: {glued}; with a plain `save_env boot_success`: {right}", glued > 0 and right == 0, True),
    ]


def main() -> int:
    table = {t: facts(t) for t in TAGS}
    ok = True
    print("fact | " + " | ".join(TAGS))
    for n in table[TAGS[0]]:
        cells = []
        for t in TAGS:
            v = table[t][n]
            ok &= v == expected(n, t)
            cells.append(("yes" if v else "no") + ("" if v == expected(n, t) else " (NOT AS EXPECTED)"))
        print(n + " | " + " | ".join(cells))
    print()
    print("08_greenboot.cfg's commands, as checked above:")
    for line in FRAGMENT:
        print("    " + line)
    print()
    for text, v, want in elsewhere():
        ok &= v == want
        print(text + " | " + ("yes" if v else "no") + ("" if v == want else " (NOT AS EXPECTED)"))
    print()
    print("every value as expected: " + ("yes" if ok else "NO"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
