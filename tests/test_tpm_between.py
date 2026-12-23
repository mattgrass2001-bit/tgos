"""lab/tpm-between.py, the program between QEMU and a lab VM's software TPM: a stand-in for each of the two, which speak as they do (E-388)."""
import hashlib
import json
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

PROGRAM = Path(__file__).resolve().parents[1] / "lab/tpm-between.py"
OK, FAILURE = "00000000", "00000101"


class Tpm(threading.Thread):
    """swtpm's two channels: each control command is answered with success, and each TPM command is kept and answered with success."""

    def __init__(self, path):
        super().__init__(daemon=True)
        self.door, self.got, self.control = socket.socket(socket.AF_UNIX), [], []
        self.door.bind(str(path))
        self.door.listen(1)

    def run(self):
        control = self.door.accept()[0]
        while True:
            said, fds, _, _ = socket.recv_fds(control, 4096, 1)
            if not said:
                return
            self.control.append(int.from_bytes(said[:4], "big"))
            for fd in fds:
                threading.Thread(target=self.commands, args=(socket.socket(fileno=fd),), daemon=True).start()
            control.sendall(bytes(4))

    def commands(self, data):
        while x := data.recv(4096):
            while x:                                                                # whole commands, one or more
                size = int.from_bytes(x[2:6], "big")
                self.got.append(x[:size])
                x = x[size:]
                data.sendall(bytes.fromhex("80010000000a00000000"))


def extend(pcr, word, banks=(("sha256", 11), ("sha384", 12))):
    session = bytes.fromhex("400000090000000000")
    body = pcr.to_bytes(4, "big") + len(session).to_bytes(4, "big") + session + len(banks).to_bytes(4, "big")
    body += b"".join(kind.to_bytes(2, "big") + hashlib.new(name, word).digest() for name, kind in banks)
    return b"\x80\x02" + (10 + len(body)).to_bytes(4, "big") + (0x182).to_bytes(4, "big") + body


class Vm:
    def __init__(self, tmp, refuse):
        self.log, self.tpm = tmp / "log", Tpm(tmp / "real")
        self.tpm.start()
        self.program = subprocess.Popen([sys.executable, "-I", str(PROGRAM), str(tmp / "real"), str(tmp / "here"), str(self.log), str(refuse)])
        self.control = socket.socket(socket.AF_UNIX)
        for _ in range(100):
            try:
                self.control.connect(str(tmp / "here"))
                break
            except OSError:
                time.sleep(0.1)
        self.data, theirs = socket.socketpair()
        for s in (self.control, self.data):
            s.settimeout(20)
        socket.send_fds(self.control, [(0x10).to_bytes(4, "big")], [theirs.fileno()])
        theirs.close()
        assert self.control.recv(16) == bytes(4)

    def start(self):
        self.control.sendall((2).to_bytes(4, "big") + bytes(4))                    # CMD_INIT
        assert self.control.recv(16) == bytes(4)

    def ask(self, command, parts=1):
        step = -(-len(command) // parts)
        for at in range(0, len(command), step):
            self.data.sendall(command[at:at + step])
            time.sleep(0.02 if parts > 1 else 0)
        return self.data.recv(16)[6:10].hex()

    def end(self):
        self.control.close()
        self.data.close()
        assert self.program.wait(20) == 0
        return [json.loads(x) for x in self.log.read_text().splitlines()]


@pytest.mark.parametrize("refuse, answers", [(0, [OK] * 3), (1, [FAILURE, OK, OK]), (3, [OK, OK, FAILURE])])
def test_it_refuses_the_one_that_was_asked_for_in_each_start_and_the_tpm_never_sees_it(refuse, answers, tmp_path):
    vm, words, other = Vm(tmp_path, refuse), [b"enter-initrd", b"posture", b"deployment"], extend(4, b"grub")
    for _ in range(2):
        vm.start()
        assert vm.ask(other) == OK                                                  # another PCR neither counts nor is noted
        assert [vm.ask(extend(11, w)) for w in words] == answers
    said = vm.end()
    assert vm.tpm.got == [c for _ in range(2) for c in [other, *(extend(11, w) for n, w in enumerate(words, 1) if n != refuse)]]
    assert vm.tpm.control == [0x10, 2, 2]
    assert said == [x for s in (1, 2) for x in [{"start": s}, *({"start": s, "extend": n, "sha256": hashlib.sha256(w).hexdigest(), "refused": n == refuse}
                                                               for n, w in enumerate(words, 1))]]


def test_a_command_in_pieces_and_the_other_order_of_the_digests(tmp_path):
    vm = Vm(tmp_path, 0)
    vm.start()
    whole = extend(11, b"word", banks=(("sha1", 4), ("sha384", 12), ("sha256", 11)))
    assert vm.ask(whole, parts=4) == OK
    assert vm.end()[1]["sha256"] == hashlib.sha256(b"word").hexdigest()
    assert vm.tpm.got == [whole]


def test_two_commands_that_arrive_at_once_are_two(tmp_path):
    """QEMU sends one and waits. Should two ever arrive together, both are read, noted and passed on, and none waits for a third."""
    vm = Vm(tmp_path, 0)
    vm.start()
    one, two = extend(11, b"one"), extend(11, b"two")
    vm.data.sendall(one + two)
    said = b""
    while len(said) < 20:
        said += vm.data.recv(20)
    assert [x["sha256"] for x in vm.end()[1:]] == [hashlib.sha256(w).hexdigest() for w in (b"one", b"two")]
    assert vm.tpm.got == [one, two]
