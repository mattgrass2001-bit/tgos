#!/usr/bin/env python3
"""Between QEMU and the software TPM of a lab VM: notes every start of the TPM and every word that goes into PCR 11, and can refuse one of them. LAB ONLY.

  tpm-between.py REAL HERE LOG [REFUSE]

REAL is swtpm's control socket, HERE the socket that QEMU gets in its place. REFUSE N: the N-th extend of PCR 11 after each start of the machine does not
reach the TPM, and the VM gets TPM_RC_FAILURE for it, as from a TPM with a fault; 0 (the default) refuses none. LOG gets one line of JSON for each start
({"start": 1}) and for each extend of PCR 11 ({"start": 1, "extend": 2, "sha256": "...", "refused": false}), so it says what reached the TPM, whatever the
VM says of itself, and also for a start that ends before it has a journal. Everything else passes through unread. Ends with QEMU.
lab/vm-start.sh puts it there when LAB_TPM_LOG is set (LAB_TPM_REFUSE is N).

The control channel is swtpm's (swtpm_ioctls(3)): QEMU hands over a socket for the TPM's commands with CMD_SET_DATAFD, and says CMD_INIT at each start or
reset of the machine. This program keeps that socket and gives swtpm one of its own.
"""
import json
import selectors
import socket
import sys

CMD_INIT, CMD_SET_DATAFD = 0x2, 0x10
PCR_EXTEND, PCR = 0x182, 11
ALG_SHA256, SIZES = 0x000B, {0x0004: 20, 0x000B: 32, 0x000C: 48, 0x000D: 64}      # TPM_ALG_SHA1, SHA256, SHA384, SHA512
REFUSED = bytes.fromhex("80010000000a00000101")            # no sessions, ten bytes, TPM_RC_FAILURE


def number(data: bytes, at: int, size: int = 4) -> int:
    return int.from_bytes(data[at:at + size], "big")


def extends_pcr_11(command: bytes) -> bool:
    return number(command, 6) == PCR_EXTEND and number(command, 10) == PCR


def sha256_of(command: bytes) -> str:
    """The SHA-256 digest of a TPM2_PCR_Extend: after the header and the PCR come the sessions with their size, then the count and the digests."""
    at = 18 + number(command, 14)
    count, at = number(command, at), at + 4
    for _ in range(count):
        kind = number(command, at, 2)
        if kind not in SIZES:
            break
        if kind == ALG_SHA256:
            return command[at + 2:at + 34].hex()
        at += 2 + SIZES[kind]
    return ""


class Between:
    def __init__(self, qemu: socket.socket, tpm: socket.socket, log, refuse: int):
        self.qemu, self.tpm, self.log, self.refuse = qemu, tpm, log, refuse
        self.starts, self.extends, self.waiting = 0, 0, b""
        self.asks = self.answers = None                    # the socket for commands that QEMU has, and the one that swtpm has
        self.which = selectors.DefaultSelector()
        self.which.register(qemu, selectors.EVENT_READ, self.from_qemu)
        self.which.register(tpm, selectors.EVENT_READ, self.from_tpm)

    def note(self, **what) -> None:
        self.log.write(json.dumps({"start": self.starts, **what}) + "\n")
        self.log.flush()

    def from_qemu(self) -> bool:
        data, fds, _, _ = socket.recv_fds(self.qemu, 1 << 16, 1)
        if not data:
            return False
        if number(data, 0) == CMD_SET_DATAFD and fds:
            for old in (self.asks, self.answers):
                if old:
                    self.which.unregister(old)
                    old.close()
            self.asks = socket.socket(fileno=fds[0])
            self.answers, theirs = socket.socketpair()
            socket.send_fds(self.tpm, [data], [theirs.fileno()])
            theirs.close()
            self.which.register(self.asks, selectors.EVENT_READ, self.command)
            self.which.register(self.answers, selectors.EVENT_READ, self.answer)
            return True
        if number(data, 0) == CMD_INIT:
            self.starts, self.extends, self.waiting = self.starts + 1, 0, b""
            self.note()
        self.tpm.sendall(data)
        return True

    def from_tpm(self) -> bool:
        data = self.tpm.recv(1 << 16)
        self.qemu.sendall(data)
        return bool(data)

    def command(self) -> bool:
        data = self.asks.recv(1 << 16)
        self.waiting += data
        while len(self.waiting) >= 10 and len(self.waiting) >= number(self.waiting, 2) >= 10:
            size = number(self.waiting, 2)
            command, self.waiting = self.waiting[:size], self.waiting[size:]
            refused = False
            if extends_pcr_11(command):
                self.extends += 1
                refused = self.extends == self.refuse
                self.note(extend=self.extends, sha256=sha256_of(command), refused=refused)
            if refused:
                self.asks.sendall(REFUSED)
            else:
                self.answers.sendall(command)
        return bool(data)

    def answer(self) -> bool:
        data = self.answers.recv(1 << 16)
        self.asks.sendall(data)
        return bool(data)

    def run(self) -> None:
        while all(key.data() for key, _ in self.which.select()):
            pass


def main(argv: list[str]) -> int:
    real, here, log, refuse = argv[0], argv[1], argv[2], int(argv[3]) if len(argv) > 3 else 0
    with socket.socket(socket.AF_UNIX) as door, socket.socket(socket.AF_UNIX) as tpm, open(log, "w") as out:
        tpm.connect(real)
        door.bind(here)
        door.listen(1)
        door.settimeout(60)
        with door.accept()[0] as qemu:
            qemu.settimeout(None)
            try:
                Between(qemu, tpm, out, refuse).run()
            except OSError as exc:                         # QEMU or swtpm was ended in the middle of a command
                print(f"tpm-between.py: {exc}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
