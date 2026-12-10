#!/usr/bin/env python3
"""Run a program in a pseudo-terminal for some seconds and print the screen it left, for tests of terminal programs on TGOS
(which has no script(1)).

    python3 pty-screen.py SECONDS COMMAND [ARGS...]

The terminal is 120x40 with TERM=xterm-256color. The usual queries of a terminal program (cursor position, device attributes) get
an answer, so a program that waits for one does not hang. After SECONDS the program gets SIGTERM, then SIGKILL. The output is the
final screen, drawn by a small terminal emulator (cursor moves, erasing, scrolling), because full-screen programs such as Claude
Code place their words with cursor moves: stripping the escape sequences alone leaves one word per line.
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

ROWS, COLS = 40, 120
CSI = re.compile(r"\x1b\[([0-9;?<>=:]*)([ -/]*)([@-~])")


def render(text, rows=ROWS, cols=COLS):
    """The screen after `text`: a list of `rows` strings. Handles what full-screen programs use; colours and modes are ignored."""
    screen = [[" "] * cols for _ in range(rows)]
    r = c = 0
    saved = (0, 0)

    def newline():
        nonlocal r
        r += 1
        if r >= rows:
            screen.pop(0)
            screen.append([" "] * cols)
            r = rows - 1

    i = 0
    while i < len(text):
        ch = text[i]
        if ch == "\x1b":
            m = CSI.match(text, i)
            if m:
                params, final = m.group(1), m.group(3)
                private = params[:1] in ("?", "<", ">", "=")
                nums = [int(x) if x.isdigit() else 0 for x in params.lstrip("?<>=").replace(":", ";").split(";")] if params else []

                def n(k, default=1):
                    return nums[k] if len(nums) > k and nums[k] else default

                if final in "Hf":
                    r, c = n(0) - 1, n(1) - 1
                elif final == "G" or final == "`":
                    c = n(0) - 1
                elif final == "d":
                    r = n(0) - 1
                elif final == "A":
                    r -= n(0)
                elif final == "B":
                    r += n(0)
                elif final == "C":
                    c += n(0)
                elif final == "D":
                    c -= n(0)
                elif final == "E":
                    r, c = r + n(0), 0
                elif final == "F":
                    r, c = r - n(0), 0
                elif final == "J":
                    mode = n(0, 0)
                    if mode in (2, 3):
                        screen = [[" "] * cols for _ in range(rows)]
                    elif mode == 0:
                        screen[r][c:] = [" "] * (cols - c)
                        for k in range(r + 1, rows):
                            screen[k] = [" "] * cols
                    elif mode == 1:
                        for k in range(r):
                            screen[k] = [" "] * cols
                        screen[r][: c + 1] = [" "] * (c + 1)
                elif final == "K":
                    mode = n(0, 0)
                    if mode == 0:
                        screen[r][c:] = [" "] * (cols - c)
                    elif mode == 1:
                        screen[r][: c + 1] = [" "] * (c + 1)
                    else:
                        screen[r] = [" "] * cols
                elif final in "hl" and private and any(x in (47, 1047, 1049) for x in nums):
                    screen = [[" "] * cols for _ in range(rows)]  # the alternate screen, entered or left: a blank page
                r, c = max(0, min(rows - 1, r)), max(0, min(cols - 1, c))
                i = m.end()
                continue
            nxt = text[i + 1:i + 2]
            if nxt == "]":  # OSC: up to BEL or ESC \
                end = min([p for p in (text.find("\x07", i), text.find("\x1b\\", i)) if p != -1] or [len(text)])
                i = end + (2 if text.startswith("\x1b\\", end) else 1)
                continue
            if nxt in ("(", ")"):
                i += 3
                continue
            if nxt == "7":
                saved = (r, c)
            elif nxt == "8":
                r, c = saved
            elif nxt == "M":
                r = max(0, r - 1)
            elif nxt == "D":
                newline()
            elif nxt == "E":
                newline()
                c = 0
            i += 2
            continue
        if ch == "\r":
            c = 0
        elif ch == "\n":
            newline()
        elif ch == "\b":
            c = max(0, c - 1)
        elif ch == "\t":
            c = min(cols - 1, (c // 8 + 1) * 8)
        elif ch >= " ":
            if c >= cols:
                c = 0
                newline()
            screen[r][c] = ch
            c += 1
        i += 1
    return ["".join(line).rstrip() for line in screen]


def main():
    secs, cmd = float(sys.argv[1]), sys.argv[2:]
    pid, fd = pty.fork()
    if pid == 0:
        fcntl.ioctl(0, termios.TIOCSWINSZ, struct.pack("HHHH", ROWS, COLS, 0, 0))
        os.environ["TERM"] = "xterm-256color"
        os.execvp(cmd[0], cmd)
    out, end = b"", time.time() + secs
    while time.time() < end:
        r, _, _ = select.select([fd], [], [], 0.3)
        if fd not in r:
            continue
        try:
            data = os.read(fd, 65536)
        except OSError:
            break
        if not data:
            break
        out += data
        if b"\x1b[6n" in data:
            os.write(fd, b"\x1b[1;1R")
        if b"\x1b[c" in data or b"\x1b[0c" in data:
            os.write(fd, b"\x1b[?62;22c")
    for sig in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.kill(pid, sig)
            time.sleep(1)
        except ProcessLookupError:
            break
    lines = render(out.decode("utf-8", "replace"))
    while lines and not lines[-1]:
        lines.pop()
    print("\n".join(lines))
    print(f"--- the screen after {secs:g} s ({len(out)} bytes of terminal output)")


if __name__ == "__main__":
    main()
