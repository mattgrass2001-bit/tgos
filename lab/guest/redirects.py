#!/usr/bin/python3
"""Does this PC obey a router that sends its traffic elsewhere (ICMP redirect, D-270)? Root runs it, in a lab VM.

It builds a small network beside the PC's own: the PC, a first router that the PC knows, and a second one with an address behind it. All three are on one wire, so the first router sends each packet on over the wire it
came from, and tells the PC to use the second one, as every Linux router does. Nothing is forged. Printed are the way that the PC takes before and after, and whether the address answers, for IPv4 and IPv6. The network is
taken away at the end.

    redirects.py [obey]     obey: give the kernel's own default (1) to the PC's end of the wire first, to see that a redirect does arrive
"""
import json
import re
import socket
import struct
import subprocess
import sys
import time
from pathlib import Path

WIRE, FIRST, SECOND = "lab-wire", "lab-first", "lab-second"
FAR = {4: "10.77.2.9", 6: "fd77:2::9"}
if not Path("/proc/sys/net/ipv6").exists():                # a kernel without IPv6, such as a cloud container's
    del FAR[6]
ADDRESSES = ("10.77.1.{}/24",) + ("fd77:1::{}/64", "fe80::{}/64") * (6 in FAR)
WAYS = {version: way for version, way in {4: ("10.77.2.0/24", "10.77.1.{}"), 6: ("fd77:2::/64", "fe80::{}")}.items() if version in FAR}


def run(command: str, check: bool = True) -> str:
    done = subprocess.run(command.split(), capture_output=True, text=True)
    if check and done.returncode:
        raise SystemExit(f"{command}: {done.stderr.strip()}")
    return done.stdout


def build() -> None:
    for space in (FIRST, SECOND, WIRE):
        run(f"ip netns add {space}")
        for name in ("ipv4.conf.all.forwarding", "ipv4.conf.all.send_redirects", "ipv4.conf.default.send_redirects") + ("ipv6.conf.all.forwarding",) * (6 in FAR):
            run(f"ip netns exec {space} sysctl -qw net.{name}={int(space != WIRE)}")
        run(f"ip -n {space} link set lo up")
    run(f"ip -n {WIRE} link add wire type bridge")
    run(f"ip -n {WIRE} link set wire up")
    for end, space in ((WIRE, None), ("first", FIRST), ("second", SECOND)):
        run(f"ip link add {end} {f'netns {space} ' if space else ''}type veth peer name port netns {WIRE}")
        run(f"ip -n {WIRE} link set port name {end} master wire up")
        if not space and Path("/run/udev/control").exists():         # udev gives the PC's new card another hardware address and the PC's settings a moment later: wait for both
            run("udevadm settle --timeout=30")
        inside = f"ip -n {space}" if space else "ip"
        number = {None: 2, FIRST: 1, SECOND: 3}[space]
        if 6 in FAR:
            run(f"{inside} link set {end} addrgenmode none")
        run(f"{inside} link set {end} up")
        for address in ADDRESSES:
            run(f"{inside} address add {address.format(number)} dev {end}" + " nodad" * (":" in address))
    for far in FAR.values():
        run(f"ip -n {SECOND} address add {far} dev lo")
    for inside, device, number in (("ip", WIRE, 1), (f"ip -n {FIRST}", "first", 3)):
        for version, (net, router) in WAYS.items():
            run(f"{inside} -{version} route add {net} via {router.format(number)} dev {device}")


def way(version: int) -> str:
    return re.search(r" via (\S+)", run(f"ip -{version} route get {FAR[version]}"))[1]


def ask(version: int, far: str) -> int:
    """How many of four echo questions, 0.3 seconds apart, are answered. Not with `ping`: it counts the router's messages as errors, and stops before its questions are asked."""
    question = lambda n: struct.pack("!BBHHH", *((8, 0, 0xFFFF - 0x0800 - 0x4C42 - n) if version == 4 else (128, 0, 0)), 0x4C42, n)      # (over IPv6 the kernel fills the checksum in)
    with socket.socket({4: socket.AF_INET, 6: socket.AF_INET6}[version], socket.SOCK_RAW, {4: socket.IPPROTO_ICMP, 6: socket.IPPROTO_ICMPV6}[version]) as s:
        answered = set()
        for n in range(4):
            s.sendto(question(n), (far, 0))
            end = time.monotonic() + (0.3 if n < 3 else 2)
            while len(answered) < 4 and (left := end - time.monotonic()) > 0:
                s.settimeout(left)
                try:
                    got, who = s.recvfrom(2000)
                except TimeoutError:
                    break
                got = got[(got[0] & 15) * 4:] if version == 4 else got                 # an IPv4 packet comes with its head
                if who[0] == far and got[0] == {4: 0, 6: 129}[version] and got[4:6] == b"\x4c\x42":
                    answered.add(got[7])
    return len(answered)


def main(obey: bool) -> None:
    try:
        build()
        kept = {version: open(f"/proc/sys/net/ipv{version}/conf/{WIRE}/accept_redirects").read().strip() for version in FAR}
        if obey:
            for version in FAR:
                run(f"sysctl -qw net.ipv{version}.conf.{WIRE}.accept_redirects=1")
        said = {}
        for version, far in FAR.items():
            before = way(version)
            answers = ask(version, far)
            time.sleep(0.5)
            said[f"IPv{version}"] = {"setting of a new network card": kept[version], "before": before, "after": way(version), "answers of 4": answers}
        print(json.dumps(said))
    finally:
        run(f"ip link delete {WIRE}", check=False)
        for space in (FIRST, SECOND, WIRE):
            run(f"ip netns delete {space}", check=False)


if __name__ == "__main__":
    main(sys.argv[1:] == ["obey"])
