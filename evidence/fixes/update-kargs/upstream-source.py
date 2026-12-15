#!/usr/bin/python3 -I
"""E-130: the facts about bootc, rpm-ostree and uupd that tgos-update-kargs relies on, checked in their source at the versions in the
0.1.8 base (bootc 1.17.1, rpm-ostree 2026.3, ostree 2026.4, uupd 1.5.9: evidence/M4/0.1.8/base/logs/compare/userspace.txt).

    python3 -I evidence/fixes/update-kargs/upstream-source.py fetch DIR     download the files below into DIR
    python3 -I evidence/fixes/update-kargs/upstream-source.py check DIR     print each fact with the line it rests on

The output of `check` is upstream-source.txt. It exits 1 if a fact does not hold.
"""
import re
import sys
import urllib.request
from pathlib import Path

RAW = "https://raw.githubusercontent.com"
FILES = {
    "bootc_kargs.rs": f"{RAW}/bootc-dev/bootc/v1.17.1/crates/lib/src/bootc_kargs.rs",
    "rpmostree-builtin-kargs.cxx": f"{RAW}/coreos/rpm-ostree/v2026.3/src/app/rpmostree-builtin-kargs.cxx",
    "rpmostreed-os.cxx": f"{RAW}/coreos/rpm-ostree/v2026.3/src/daemon/rpmostreed-os.cxx",
    "rpmostreed-transaction-types.cxx": f"{RAW}/coreos/rpm-ostree/v2026.3/src/daemon/rpmostreed-transaction-types.cxx",
    "rpmostree-sysroot-core.cxx": f"{RAW}/coreos/rpm-ostree/v2026.3/src/daemon/rpmostree-sysroot-core.cxx",
    "rpmostree-sysroot-upgrader.cxx": f"{RAW}/coreos/rpm-ostree/v2026.3/src/daemon/rpmostree-sysroot-upgrader.cxx",
    "rpmostree-clientlib.cxx": f"{RAW}/coreos/rpm-ostree/v2026.3/src/app/rpmostree-clientlib.cxx",
    "rpmostreed-sysroot.cxx": f"{RAW}/coreos/rpm-ostree/v2026.3/src/daemon/rpmostreed-sysroot.cxx",
    "bootc-deploy.rs": f"{RAW}/bootc-dev/bootc/v1.17.1/crates/lib/src/deploy.rs",
    "ostree-sysroot.c": f"{RAW}/ostreedev/ostree/v2026.4/src/libostree/ostree-sysroot.c",
    "uupd-rpmostree.go": f"{RAW}/ublue-os/uupd/v1.5.9/drv/rpmostree/rpmostree.go",
    "uupd-system.go": f"{RAW}/ublue-os/uupd/v1.5.9/drv/system/system.go",
    "uupd-main.go": f"{RAW}/ublue-os/uupd/v1.5.9/main.go",
    "uupd-root.go": f"{RAW}/ublue-os/uupd/v1.5.9/cmd/root.go",
    "uupd-update.go": f"{RAW}/ublue-os/uupd/v1.5.9/cmd/update.go",
}
# (what it shows, file, a regular expression that must match one line of it)
FACTS = [
    ("bootc: the new kargs.d's words that the old one lacks are added", "bootc_kargs.rs", r"let added_kargs: Vec<_> = remote_kargs"),
    ("bootc: the old kargs.d's words that the new one lacks are removed", "bootc_kargs.rs", r"let removed_kargs: Vec<_> = existing_kargs"),
    ("bootc: removed words go with remove_exact", "bootc_kargs.rs", r"new_kargs\.remove_exact\(arg\);"),
    ("bootc: added words are added", "bootc_kargs.rs", r"new_kargs\.add\(arg\);"),
    ("bootc: it starts from the merge deployment's parameters", "bootc_kargs.rs", r"ostree::Deployment::bootconfig\(merge_deployment\)"),
    ("bootc: the old kargs.d is the merge deployment's", "bootc_kargs.rs", r"let existing_kargs = get_kargs_in_root\(merge_root, sys_arch\)\?;"),
    ("bootc: kargs.d files are read in sorted order", "bootc_kargs.rs", r"filenames_filtered_sorted"),
    ("bootc: only *.toml files", "bootc_kargs.rs", r'Some\("toml"\)'),
    ("bootc: a file is skipped when match-architectures does not name this architecture", "bootc_kargs.rs",
     r"\.map\(\|arches\| arches\.iter\(\)\.any\(\|s\| s == sys_arch\)\)"),
    ("bootc: a file with another key is an error", "bootc_kargs.rs", r"deny_unknown_fields"),
    ("bootc: the entries of a file are joined into one command line", "bootc_kargs.rs", r'Cmdline::from\(de\.kargs\.join\(" "\)\)'),
    ("bootc: an image without kargs.d keeps the parameters, with the old kargs.d's words added to them", "bootc_kargs.rs",
     r"if !fetched_tree\.query_exists\(cancellable\) \{\n\s+kargs\.extend\(&existing_kargs\);\n\s+return Ok\(kargs\);"),
    ("bootc upgrade: the merge deployment is ostree's for the stateroot", "bootc-deploy.rs",
     r"let merge_deployment = ostree\.merge_deployment\(Some\(stateroot\)\)"),
    ("ostree: on a PC running that OS, the merge deployment is the running one", "ostree-sysroot.c",
     r"if \(self->booted_deployment\n\s+&& g_strcmp0 \(ostree_deployment_get_osname \(self->booted_deployment\), osname\) == 0\)\n\s+return g_object_ref \(self->booted_deployment\);"),
    ("rpm-ostree upgrade: a new deployment takes the parameters of the first deployment (the loaded one, else the default)",
     "rpmostree-sysroot-upgrader.cxx", r"= ostree_deployment_get_bootconfig \(self->origin_merge_deployment\);"),
    ("rpm-ostree: the first deployment of the OS is the origin merge deployment", "rpmostree-sysroot-core.cxx",
     r"^rpmostree_syscore_get_origin_merge_deployment \(OstreeSysroot \*self, const char \*osname\)"),
    ("rpm-ostree kargs: without --deploy-index it reads the pending deployment's parameters", "rpmostree-builtin-kargs.cxx",
     r"gboolean is_pending = !opt_import_proc_cmdline;"),
    ("rpm-ostree kargs: ... which is the origin merge deployment", "rpmostreed-os.cxx",
     r"target_deployment = rpmostree_syscore_get_origin_merge_deployment \(ot_sysroot, osname\);"),
    ("rpm-ostree kargs: --append-if-missing compares whole words with the current parameters", "rpmostreed-transaction-types.cxx",
     r"if \(!g_strv_contains \(kargs_strv, arg\)\)"),
    ("rpm-ostree kargs: --delete-if-present compares with the parameters before the change", "rpmostreed-transaction-types.cxx",
     r"if \(g_strv_contains \(existing_kargs_strv, arg\)\)"),
    ("rpm-ostree kargs: an unchanged result writes nothing", "rpmostreed-transaction-types.cxx",
     r'^kernel_arg_apply \(KernelArgTransaction \*self(.|\n){0,900}?if \(!changed\)\n    \{\n      rpmostree_output_message \("No changes\."\);'),
    ("rpm-ostree kargs: --append-if-missing is applied before --delete-if-present", "rpmostreed-transaction-types.cxx",
     r"for \(char \*\*iter = append_if_missing; iter && \*iter; iter\+\+\)(.|\n){0,800}?for \(char \*\*iter = delete_if_present;"),
    ("rpm-ostree: a changed deployment is staged again while the PC runs (it replaces the loaded one)", "rpmostree-sysroot-upgrader.cxx",
     r"const gboolean use_staging = \(ostree_sysroot_get_booted_deployment \(self->sysroot\) != NULL\);"),
    ("rpm-ostree: --unchanged-exit-77 then exits 77", "rpmostree-clientlib.cxx", r"invocation->exit_code = RPM_OSTREE_EXIT_UNCHANGED;"),
    ("rpm-ostree: a second command while one runs fails with \"Transaction in progress\"", "rpmostreed-sysroot.cxx",
     r'"Transaction in progress: %s\\n You can cancel'),
    ("uupd: its rpm-ostree driver runs `rpm-ostree upgrade`", "uupd-rpmostree.go", r'cli := \[\]string\{binaryPath, "upgrade"\}'),
    ("uupd: its system driver runs `bootc upgrade`", "uupd-system.go", r'cli := \[\]string\{binaryPath, "upgrade", "--quiet", "--progress-fd", "3"\}'),
]


def main(argv: list[str]) -> int:
    if len(argv) != 3 or argv[1] not in ("fetch", "check"):
        print(__doc__, file=sys.stderr)
        return 2
    d = Path(argv[2])
    if argv[1] == "fetch":
        d.mkdir(parents=True, exist_ok=True)
        for name, url in FILES.items():
            with urllib.request.urlopen(url, timeout=60) as r:
                (d / name).write_bytes(r.read())
        return 0
    ok = True
    print("# bootc 1.17.1, rpm-ostree 2026.3, ostree 2026.4, uupd 1.5.9 (raw.githubusercontent.com at those tags), read by upstream-source.py.")
    for name, url in FILES.items():
        print(f"# {name}: {url}")
    for what, name, pattern in FACTS:
        text = (d / name).read_text()
        lines = text.splitlines()
        if r"\n" in pattern:                            # a fact over several lines: where its first line is
            hits = [(text[:m.start()].count("\n") + 1, m.group(0).splitlines()[0]) for m in re.finditer(pattern, text, re.M)]
        else:
            hits = [(i + 1, ln.strip()) for i, ln in enumerate(lines) if re.search(pattern, ln)]
        ok &= bool(hits)
        print(f"{'holds' if hits else 'NOT FOUND'}: {what}")
        for n, ln in hits[:2]:
            print(f"    {name}:{n}: {ln[:150]}")
    go = [n for n in FILES if n.startswith("uupd-")]
    signals = [n for n in go if "os/signal" in (d / n).read_text()]
    print(f"{'holds' if not signals else 'NOT SO'}: uupd catches no signal: none of {', '.join(go)} imports os/signal {signals or ''}".rstrip())
    ok &= not signals
    print("all hold" if ok else "NOT ALL HOLD")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
