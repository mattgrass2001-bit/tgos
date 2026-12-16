import re, sys, os, subprocess
root = sys.argv[1]
mk = open(os.path.join(root, "grub-core/Makefile.core.def")).read()
f2m = {}
for blk in re.finditer(r"module = \{(.*?)\n\};", mk, re.S):
    b = blk.group(1)
    name = re.search(r"name = (\S+);", b).group(1)
    for m in re.finditer(r"(\w+) = ([\w/.\-]+\.c);", b):
        key, path = m.group(1), m.group(2)
        f2m.setdefault(path, set()).add((name, key))
kern = re.search(r"kernel = \{(.*?)\n\};", mk, re.S).group(1)
for m in re.finditer(r"(\w+) = ([\w/.\-]+\.c);", kern):
    f2m.setdefault(m.group(2), set()).add(("KERNEL", m.group(1)))
pat = re.compile(r"\b(grub_file_open|grub_buffile_open|grub_video_bitmap_load|grub_font_load|grub_elf_open|grub_dl_load_file|grub_file_get_device_name|grub_disk_open)\s*\(")
for dp, dn, fn in os.walk(os.path.join(root, "grub-core")):
    for f in fn:
        if not f.endswith(".c"): continue
        p = os.path.join(dp, f); rel = os.path.relpath(p, os.path.join(root, "grub-core"))
        lines = open(p, errors="replace").read().split("\n")
        func = "?"
        for i, l in enumerate(lines, 1):
            m = re.match(r"^(?:static\s+)?[\w\s\*]*?\b(\w+)\s*\(", l)
            if m and not l.startswith((" ", "\t", "#")) and not l.rstrip().endswith(";"):
                func = m.group(1)
            mm = pat.search(l)
            if mm and not l.lstrip().startswith(("*", "/*", "//")):
                mods = ",".join(sorted(f"{n}:{k}" for n, k in f2m.get(rel, {("UNBUILT", "-")})))
                print(f"{rel}:{i}\t{func}\t{mm.group(1)}\t{mods}")
