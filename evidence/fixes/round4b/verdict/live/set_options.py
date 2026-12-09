#!/usr/bin/python3
"""Guest (root): replace the 'options' line of a BLS entry with stdin's text. usage: set_options.py ENTRY.conf"""
import sys
path = sys.argv[1]
new = sys.stdin.read().strip()
lines = open(path).read().splitlines()
out = [("options " + new) if l.startswith("options ") else l for l in lines]
open(path, "w").write("\n".join(out) + "\n")
print("options now:", new)
