#!/usr/bin/python3
"""Search every text file below the given folders as rollback-check.py searches a file, and print what it would stop at. For a guess at false stops in trees that are not Bazzite's.
usage: scan-tree.py CHECK FOLDER..."""
import importlib.util
import sys
from pathlib import Path

spec = importlib.util.spec_from_file_location("rc", sys.argv[1])
rc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rc)
n = 0
for folder in sys.argv[2:]:
    for path in sorted(Path(folder).rglob("*")):
        if (text := rc.text_of(path)) is None:
            continue
        n += 1
        parts = rc.recipes(text) if rc.is_just(path) else {"": rc.joined(text)}
        for recipe, body in parts.items():
            if m := rc.COMMAND.search(body):
                print(f"{path}: runs `{m[1]}`")
            if option := rc.unprotects(body):
                print(f"{path}: may take a protected word away (`{option}`)")
print(f"{n} text files searched", file=sys.stderr)
