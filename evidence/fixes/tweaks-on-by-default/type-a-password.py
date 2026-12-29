"""Types a password where sudo asks for it, as the account "gamer" at a terminal, and says what the terminal showed. Its only argument is what is typed before Enter,
the password of that made-up account and slips."""
import os
import pty
import re
import sys
import time

child, terminal = pty.fork()
if not child:
    os.setgroups(os.getgrouplist("gamer", 1000))
    os.setgid(1000)
    os.setuid(1000)
    # "-v" asks for the password and starts no program: a program would need limits (pam_limits) that this container may not set
    os.execv("/usr/bin/bash", ["bash", "-c", "sudo -K; sudo -v -p 'Password: ' && echo done || echo refused"])


def until(*texts: str) -> str:
    said, end = "", time.monotonic() + 20
    while not any(x in said for x in texts) and time.monotonic() < end:
        try:
            said += os.read(terminal, 4096).decode()
        except OSError:
            break
    return said


until("Password: ")
for letter in sys.argv[1]:
    os.write(terminal, letter.encode())
    time.sleep(0.02)
os.write(terminal, b"\n")
said = until("done", "refused", "Sorry")
# sudo takes the asterisks away again when Enter is pressed: it writes "backspace, blank, backspace" for each
shown = re.sub(r"\x08 \x08|\r|\n|done", "", said)
print(shown or "nothing shown", "and it is accepted" if "done" in said else "and it is refused")
os.close(terminal)
