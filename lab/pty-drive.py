#!/usr/bin/env python3
"""Answer a program's questions in a pseudo-terminal, for tests of interactive scripts on TGOS (which has no expect).

    python3 pty-drive.py SECONDS 'REGEX=>ANSWER' ... -- COMMAND [ARGS...]

Each rule: when the output that no rule has used yet contains REGEX (Python syntax), ANSWER and Enter are typed; a rule fires again
for a later match. In ANSWER, $NAME is taken from the environment, so a password need not be on a command line. Output is matched
and printed without escape sequences. The last line is 'exit: N' (the program's exit status) or 'exit: killed after SECONDS s'.
The program sees a real terminal (120x40): sudo asks for its password there and does not echo it.
"""
import fcntl
import os
import pty
import re
import select
import signal
import struct
import sys
import termios
import time

ANSI = re.compile(r"\x1b\[[0-9;?<>=]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b[()][A-Z0-9]|\x1b[=>78DEHM]")


def plain(text):
    return ANSI.sub("", text).replace("\r", "")


def main():
    args = sys.argv[1:]
    if "--" not in args or len(args) < 3:
        raise SystemExit(__doc__)
    cut = args.index("--")
    secs, rules, cmd = float(args[0]), [r.split("=>", 1) for r in args[1:cut]], args[cut + 1:]
    rules = [(re.compile(rx), os.path.expandvars(answer)) for rx, answer in rules]
    pid, fd = pty.fork()
    if pid == 0:
        fcntl.ioctl(0, termios.TIOCSWINSZ, struct.pack("HHHH", 40, 120, 0, 0))
        os.environ["TERM"] = "xterm-256color"
        os.execvp(cmd[0], cmd)
    transcript, pending, end, status, eof = [], "", time.time() + secs, None, False
    while time.time() < end:
        r, _, _ = select.select([fd], [], [], 0.3)
        if fd in r:
            try:
                data = os.read(fd, 65536)
            except OSError:
                data = b""
            if not data:
                eof = True
                break
            text = plain(data.decode("utf-8", "replace"))
            transcript.append(text)
            pending += text
        fired = True
        while fired:
            fired = False
            for rx, answer in rules:
                m = rx.search(pending)
                if m:
                    os.write(fd, answer.encode() + b"\r")
                    pending = pending[m.end():]
                    fired = True
                    break
    grace = time.time() + (5 if eof else 0)  # the terminal closed: give the program a moment to finish exiting
    try:
        while True:
            done, st = os.waitpid(pid, os.WNOHANG)
            if done:
                status = os.waitstatus_to_exitcode(st)
                break
            if time.time() >= grace:
                os.kill(pid, signal.SIGKILL)
                os.waitpid(pid, 0)
                status = f"killed after {secs:g} s"
                break
            time.sleep(0.1)
    except ChildProcessError:
        status = "unknown"
    print("".join(transcript).rstrip("\n"))
    print(f"exit: {status}")


if __name__ == "__main__":
    main()
