#!/usr/bin/env python3
"""Runs one virtual PC (QEMU without KVM, OVMF) from a fresh copy of a test disk, types on its serial console
and records what appears. Run it inside this folder.

  drive.py NAME DISK ORDER [--sb] [--tpm] STEP...
  STEP: expect:REGEX[@SECONDS]  type:TEXT (Enter is added)  key:up|down|enter|esc  wait:SECONDS  snap:LABEL

logs/NAME.serial.raw  every byte of the serial console
logs/NAME.txt         what was typed, the screens at each snap (as a terminal shows them), the start entries afterwards
"""
import os
import re
import select
import shutil
import socket
import subprocess
import sys
import time

import pyte

name, disk, order = sys.argv[1:4]
rest = sys.argv[4:]
sb, tpm = "--sb" in rest, "--tpm" in rest
steps = [s for s in rest if not s.startswith("--")]
run = f"run/{name}"
shutil.rmtree(run, ignore_errors=True)
os.makedirs(run)
os.makedirs("logs", exist_ok=True)
shutil.copy(f"disks/{disk}.img", f"{run}/disk.img")
code = "/usr/share/OVMF/OVMF_CODE_4M.secboot.fd" if sb else "/usr/share/OVMF/OVMF_CODE_4M.fd"
template = "/usr/share/OVMF/OVMF_VARS_4M.ms.fd" if sb else "/usr/share/OVMF/OVMF_VARS_4M.fd"
subprocess.run(["venv/bin/python3", "vars.py", template, f"{run}/vars.fd", order]
               + (["--db", "work/standin.crt"] if sb else []), check=True)

cmd = ["qemu-system-x86_64", "-machine", "q35,smm=on" if sb else "q35", "-accel", "tcg", "-m", "1024", "-nic", "none",
       "-display", "none", "-vga", "std",
       "-drive", f"if=pflash,format=raw,unit=0,readonly=on,file={code}",
       "-drive", f"if=pflash,format=raw,unit=1,file={run}/vars.fd",
       "-drive", f"file={run}/disk.img,format=raw,if=virtio",
       "-serial", "stdio", "-monitor", f"unix:{run}/mon.sock,server=on,wait=off"]
if sb:
    cmd += ["-global", "driver=cfi.pflash01,property=secure,value=on"]
swtpm = None
if tpm:
    os.makedirs(f"{run}/tpm")
    swtpm = subprocess.Popen(["swtpm", "socket", "--tpm2", "--tpmstate", f"dir={run}/tpm",
                              "--ctrl", f"type=unixio,path={run}/swtpm.sock", "--terminate"])
    for _ in range(100):
        if os.path.exists(f"{run}/swtpm.sock"):
            break
        time.sleep(0.1)
    cmd += ["-chardev", f"socket,id=chrtpm,path={run}/swtpm.sock", "-tpmdev", "emulator,id=tpm0,chardev=chrtpm",
            "-device", "tpm-tis,tpmdev=tpm0"]

raw = open(f"logs/{name}.serial.raw", "wb")
txt = open(f"logs/{name}.txt", "w")
screen = pyte.Screen(100, 40)
stream = pyte.ByteStream(screen)
start = time.time()
seen = ""          # serial text without escape sequences, since the last key typed
ansi = re.compile(r"\x1b\[[0-9;?=]*[A-Za-z]|\x1b[()][AB0]|\x1b[=>c]|\r")


def log(line):
    txt.write(f"[{time.time() - start:6.1f}s] {line}\n")
    txt.flush()


def pump(seconds):
    global seen
    end = time.time() + seconds
    while True:
        left = end - time.time()
        r, _, _ = select.select([qemu.stdout], [], [], max(0, min(left, 0.2)))
        if r:
            data = os.read(qemu.stdout.fileno(), 65536)
            if not data:
                return
            raw.write(data)
            raw.flush()
            stream.feed(data)
            seen += ansi.sub("", data.decode("utf-8", "replace"))
        if time.time() >= end:
            return


def monitor(command):
    s = socket.socket(socket.AF_UNIX)
    s.connect(f"{run}/mon.sock")
    time.sleep(0.2)
    s.recv(65536)
    s.sendall((command + "\n").encode())
    time.sleep(1.5)
    s.close()


def send(data):
    for i in range(len(data)):
        if data[i:i + 1] == b"\x1b":            # an escape sequence goes in one piece
            qemu.stdin.write(data[i:])
            qemu.stdin.flush()
            break
        qemu.stdin.write(data[i:i + 1])
        qemu.stdin.flush()
        pump(0.15)


log(f"disk={disk}.img start_entries={order} secure_boot={'on' if sb else 'off'} tpm={'swtpm 2.0' if tpm else 'none'}")
log("qemu: " + " ".join(cmd))
qemu = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, bufsize=0)
failed = False
try:
    for step in steps:
        kind, _, arg = step.partition(":")
        if kind == "expect":
            pattern, _, secs = arg.rpartition("@") if "@" in arg else (arg, "", "120")
            limit = time.time() + float(secs)
            while not re.search(pattern, seen) and time.time() < limit and qemu.poll() is None:
                pump(0.5)
            found = bool(re.search(pattern, seen))
            log(f"expect /{pattern}/ within {secs}s: {'seen' if found else 'NOT SEEN'}")
            failed |= not found
        elif kind == "type":
            seen = ""
            log(f"TYPED: {arg}  (+ Enter)")
            send(arg.encode() + b"\r")
        elif kind == "key":
            seen = ""
            log(f"KEY: {arg}")
            send({"up": b"\x1b[A", "down": b"\x1b[B", "enter": b"\r", "esc": b"\x1b"}[arg])
            pump(1.5)
        elif kind == "wait":
            pump(float(arg))
            log(f"waited {arg}s")
        elif kind == "snap":
            pump(1)
            lines = [l.rstrip() for l in screen.display]
            while lines and not lines[-1]:
                lines.pop()
            log(f"SCREEN '{arg}' (serial console, 100x40):")
            txt.write("\n".join("    | " + l for l in lines) + "\n")
            monitor(f"screendump logs/{name}-{arg}.png -f png")
finally:
    qemu.kill()
    qemu.wait()
    if swtpm:
        swtpm.kill()
        swtpm.wait()

starts = re.findall(r'BdsDxe: (?:loading|starting|failed to load|failed to start)[^\n]*',
                    ansi.sub("\n", open(f"logs/{name}.serial.raw", "rb").read().decode("utf-8", "replace")))
log("the firmware's own lines about start entries, in order:")
for l in starts:
    txt.write("    " + l + "\n")
dump = subprocess.run(["venv/bin/virt-fw-vars", "-i", f"{run}/vars.fd", "-p", "-v"], capture_output=True, text=True).stdout
log("the start entries in the variable store after the run:")
keep = False
for l in dump.splitlines():
    if not l.startswith(" "):
        keep = bool(re.match(r"(name=)?Boot(Order|Next|[0-9A-F]{4})\b", l))
    if keep:
        txt.write("    " + l + "\n")
shutil.rmtree(run, ignore_errors=True)
print(f"{name}: {'some expected text NOT SEEN' if failed else 'ok'}")
