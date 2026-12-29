#!/usr/bin/python3
"""`udevadm test` starts no PROGRAM of a rule and takes each for a yes. This asks the questions of TGOS's rules for real and writes the rules with the answers in their place to /run/udev/rules.d, which counts before
/usr/lib: a yes becomes a file that is there, a no one that is not. For the-rest.sh, in the unpacked base."""
import re
import shlex
import subprocess
from pathlib import Path

run = Path("/run/udev/rules.d")
run.mkdir(parents=True, exist_ok=True)
for rules in Path("/usr/lib/udev/rules.d").glob("72-tgos-*.rules"):
    (run / rules.name).write_text(re.sub(r'PROGRAM(==|!=)"([^"]*)"', lambda m: f'TEST{m[1]}"{"/" if subprocess.run(shlex.split(m[2])).returncode == 0 else "/not-there"}"', rules.read_text()))
